<script lang="ts">
	import { api, ApiError } from '$lib/api';
	import AddPanel from '$lib/components/AddPanel.svelte';
	import Meter from '$lib/components/Meter.svelte';
	import PhoneFolder from '$lib/components/PhoneFolder.svelte';
	import StatusCell from '$lib/components/StatusCell.svelte';
	import { listAudio, saveInto, savedIn, type FolderHandle } from '$lib/folder';
	import { duration, filesize, totalSize } from '$lib/format';
	import { canSave, inFlight, needsDownload, nextSort, visibleTracks, type Sort, type SortKey, type StatusFilter } from '$lib/table';
	import type { Track } from '$lib/types';

	let tracks = $state<Track[]>([]);
	let loading = $state(true);
	let problem = $state('');

	let query = $state('');
	let statusFilter = $state<StatusFilter>('all');
	let sort = $state<Sort>({ key: 'added_at', direction: 'desc' });
	let selected = $state<Set<string>>(new Set());

	let editing = $state<{ id: string; field: 'artist' | 'title' | 'album' } | null>(null);
	let editValue = $state('');

	let folder = $state.raw<FolderHandle | null>(null);
	let folderFiles = $state.raw<string[]>([]);
	let saving = $state<Set<string>>(new Set());
	const isSaved = $derived(savedIn(folderFiles));

	const rows = $derived(visibleTracks(tracks, { query, status: statusFilter, sort }));
	const pendingCount = $derived(tracks.filter(needsDownload).length);
	const doneCount = $derived(tracks.filter((t) => t.status === 'done' && t.file_present).length);
	// Only files actually on disk. Counting a `done` row whose file has gone would put a
	// size next to "1 on disk" that no amount of looking in the folder could account for.
	const bytes = $derived(
		tracks.reduce((sum, t) => sum + (t.status === 'done' && t.file_present ? (t.filesize ?? 0) : 0), 0)
	);
	const allShownSelected = $derived(rows.length > 0 && rows.every((t) => selected.has(t.video_id)));

	const COLUMNS: { key: SortKey; label: string; numeric?: boolean }[] = [
		{ key: 'status', label: 'Status' },
		{ key: 'artist', label: 'Artist' },
		{ key: 'title', label: 'Title' },
		{ key: 'album', label: 'Album' },
		{ key: 'duration_s', label: 'Length', numeric: true },
		{ key: 'bitrate_kbps', label: 'Quality', numeric: true },
		{ key: 'filesize', label: 'Size', numeric: true }
	];

	async function load() {
		try {
			tracks = await api.tracks();
			problem = '';
		} catch (error) {
			problem = error instanceof ApiError ? error.message : String(error);
		} finally {
			loading = false;
		}
	}

	$effect(() => {
		load();
	});

	// The server downloads on its own, so look again while it has work to do.
	const working = $derived(inFlight(tracks));
	$effect(() => {
		if (!working) return;
		const timer = setInterval(load, 2000);
		return () => clearInterval(timer);
	});

	async function save(track: Track) {
		const target = folder;
		if (!target || !track.filepath) return;
		saving = new Set([...saving, track.video_id]);
		try {
			await saveInto(target, track.filepath, api.fileUrl(track.video_id));
			folderFiles = await listAudio(target);
			problem = '';
		} catch (error) {
			problem = `Could not save ${track.title}: ${error instanceof Error ? error.message : error}`;
		} finally {
			saving = new Set([...saving].filter((id) => id !== track.video_id));
		}
	}

	function toggleAll() {
		selected = allShownSelected ? new Set() : new Set(rows.map((t) => t.video_id));
	}

	function toggle(id: string) {
		const next = new Set(selected);
		if (next.has(id)) next.delete(id);
		else next.add(id);
		selected = next;
	}

	function startEdit(track: Track, field: 'artist' | 'title' | 'album') {
		editing = { id: track.video_id, field };
		editValue = (track[field] ?? '') as string;
	}

	async function commitEdit() {
		if (!editing) return;
		const { id, field } = editing;
		const track = tracks.find((t) => t.video_id === id);
		editing = null;
		if (!track || editValue === (track[field] ?? '')) return;
		try {
			const updated = await api.update(id, { [field]: editValue });
			tracks = tracks.map((t) => (t.video_id === id ? updated : t));
		} catch (error) {
			problem = error instanceof ApiError ? error.message : String(error);
		}
	}

	function onEditKey(event: KeyboardEvent) {
		if (event.key === 'Enter') (event.currentTarget as HTMLInputElement).blur();
		if (event.key === 'Escape') editing = null;
	}

	async function resetSelected() {
		const ids = [...selected];
		try {
			await Promise.all(ids.map((id) => api.reset(id)));
			selected = new Set();
			await load();
		} catch (error) {
			problem = error instanceof ApiError ? error.message : String(error);
		}
	}

	async function removeSelected(deleteFile: boolean) {
		const ids = [...selected];
		const what = deleteFile
			? `Remove ${ids.length} song${ids.length === 1 ? '' : 's'} and delete the audio files? The files cannot be recovered without downloading them again.`
			: `Remove ${ids.length} song${ids.length === 1 ? '' : 's'} from the list? The audio files stay on disk.`;
		if (!confirm(what)) return;
		try {
			await Promise.all(ids.map((id) => api.remove(id, deleteFile)));
			selected = new Set();
			await load();
		} catch (error) {
			problem = error instanceof ApiError ? error.message : String(error);
		}
	}
</script>

<header>
	<h1>ymdl</h1>
	<div class="counts">
		<span><b>{doneCount}</b> on disk</span>
		<span class:wanting={pendingCount > 0}><b>{pendingCount}</b> to download</span>
		<span class="dim">{totalSize(bytes)}</span>
	</div>
</header>

<main>
	<AddPanel onchange={load} />

	<PhoneFolder bind:folder bind:files={folderFiles} />

	<div class="toolbar">
		<input
			type="search"
			bind:value={query}
			placeholder="Filter by artist, title, album"
			aria-label="Filter the list"
		/>
		<div class="filters" role="group" aria-label="Show">
			{#each [['all', 'All'], ['needs-download', 'To download'], ['done', 'Downloaded'], ['failed', 'Failed']] as [value, label] (value)}
				<button
					class:active={statusFilter === value}
					onclick={() => (statusFilter = value as StatusFilter)}
					aria-pressed={statusFilter === value}>{label}</button
				>
			{/each}
		</div>
	</div>

	{#if selected.size}
		<div class="selection">
			<span>{selected.size} selected</span>
			<button onclick={resetSelected}>Download again</button>
			<button onclick={() => removeSelected(false)}>Remove from list</button>
			<button class="danger" onclick={() => removeSelected(true)}>Remove and delete files</button>
			<button class="link" onclick={() => (selected = new Set())}>Clear</button>
		</div>
	{/if}

	{#if problem}
		<p class="problem">{problem}</p>
	{/if}

	{#if loading}
		<p class="empty">Loading…</p>
	{:else if tracks.length === 0}
		<p class="empty">
			Nothing here yet. Search for a song above, or paste a YouTube link. It downloads
			by itself.
		</p>
	{:else if rows.length === 0}
		<p class="empty">No songs match this filter.</p>
	{:else}
		<table>
			<thead>
				<tr>
					<th class="pick">
						<input
							type="checkbox"
							checked={allShownSelected}
							onchange={toggleAll}
							aria-label="Select all shown"
						/>
					</th>
					{#each COLUMNS as column (column.key)}
						<th class:num={column.numeric}>
							<button onclick={() => (sort = nextSort(sort, column.key))}>
								{column.label}
								{#if sort.key === column.key}
									<span class="arrow">{sort.direction === 'asc' ? '▲' : '▼'}</span>
								{/if}
							</button>
						</th>
					{/each}
					<th class="save"><span class="sr">Save</span></th>
				</tr>
			</thead>
			<tbody>
				{#each rows as track (track.video_id)}
					<tr class:picked={selected.has(track.video_id)}>
						<td class="pick">
							<input
								type="checkbox"
								checked={selected.has(track.video_id)}
								onchange={() => toggle(track.video_id)}
								aria-label="Select {track.artist} — {track.title}"
							/>
						</td>
						<td><StatusCell {track} /></td>
						{#each ['artist', 'title', 'album'] as const as field (field)}
							<td class="text">
								{#if editing?.id === track.video_id && editing.field === field}
									<!-- svelte-ignore a11y_autofocus -->
									<input
										bind:value={editValue}
										onblur={commitEdit}
										onkeydown={onEditKey}
										autofocus
										aria-label="Edit {field}"
									/>
								{:else}
									<button class="cell" onclick={() => startEdit(track, field)} title="Click to edit">
										{track[field] || '—'}
									</button>
								{/if}
							</td>
						{/each}
						<td class="num mono">{duration(track.duration_s)}</td>
						<td class="quality"><Meter kbps={track.bitrate_kbps} codec={track.codec} /></td>
						<td class="num mono">{filesize(track.filesize)}</td>
						<td class="save">
							{#if isSaved(track.filepath)}
								<span class="saved">✓ Saved</span>
							{:else if canSave(track) && folder}
								<button onclick={() => save(track)} disabled={saving.has(track.video_id)}>
									{saving.has(track.video_id) ? 'Saving…' : 'Save'}
								</button>
							{:else if canSave(track)}
								<a href={api.fileUrl(track.video_id)} download aria-label="Save {track.title}">Save</a>
							{/if}
						</td>
					</tr>
				{/each}
			</tbody>
		</table>
		<p class="foot">
			{rows.length} of {tracks.length} shown · click any artist, title or album to edit it
		</p>
	{/if}
</main>

<style>
	header {
		display: flex;
		align-items: baseline;
		gap: 20px;
		padding: 14px 20px;
		background: var(--panel);
		border-bottom: 1px solid var(--line);
		position: sticky;
		top: 0;
		z-index: 5;
	}

	h1 {
		margin: 0;
		font-size: 15px;
		font-family: var(--mono);
		font-weight: 700;
		letter-spacing: 0.06em;
	}

	.counts {
		display: flex;
		gap: 18px;
		margin-left: auto;
		font-size: 12px;
		color: var(--ink-2);
		font-family: var(--mono);
		font-variant-numeric: tabular-nums;
	}

	.counts b {
		color: var(--ink);
	}

	.counts .wanting b {
		color: var(--amber);
	}

	.counts .dim {
		color: var(--dim);
	}

	main {
		max-width: 1200px;
		margin: 0 auto;
		padding: 16px 20px 60px;
	}

	.toolbar {
		display: flex;
		gap: 10px;
		align-items: center;
		margin-bottom: 10px;
		flex-wrap: wrap;
	}

	.toolbar input {
		flex: 1;
		min-width: 200px;
		background: var(--panel);
		border: 1px solid var(--line);
		border-radius: 4px;
		padding: 6px 10px;
	}

	.filters {
		display: flex;
		gap: 2px;
		background: var(--panel);
		border: 1px solid var(--line);
		border-radius: 4px;
		padding: 2px;
	}

	.filters button {
		background: none;
		border: none;
		padding: 4px 12px;
		border-radius: 3px;
		color: var(--dim);
		cursor: pointer;
		font-size: 12px;
		white-space: nowrap;
	}

	.filters button.active {
		background: var(--panel-2);
		color: var(--ink);
		font-weight: 600;
	}

	.selection {
		display: flex;
		gap: 8px;
		align-items: center;
		background: var(--panel-2);
		border: 1px solid var(--line-strong);
		border-radius: var(--radius);
		padding: 7px 12px;
		margin-bottom: 10px;
		font-size: 12px;
	}

	.selection button {
		background: var(--panel);
		border: 1px solid var(--line-strong);
		border-radius: 4px;
		padding: 3px 10px;
		cursor: pointer;
		font-size: 12px;
	}

	.selection button:hover {
		border-color: var(--accent);
		color: var(--accent);
	}

	.selection button.danger:hover {
		border-color: var(--alarm);
		color: var(--alarm);
	}

	.selection button.link {
		border: none;
		background: none;
		color: var(--dim);
		margin-left: auto;
	}

	table {
		width: 100%;
		border-collapse: collapse;
		background: var(--panel);
		border: 1px solid var(--line);
		border-radius: var(--radius);
		overflow: hidden;
	}

	thead th {
		text-align: left;
		border-bottom: 1px solid var(--line);
		background: var(--panel-2);
		padding: 0;
		font-weight: 600;
	}

	thead th button {
		width: 100%;
		background: none;
		border: none;
		text-align: inherit;
		padding: 8px 10px;
		cursor: pointer;
		color: var(--dim);
		font-size: 11px;
		text-transform: uppercase;
		letter-spacing: 0.06em;
		font-weight: 600;
	}

	thead th button:hover {
		color: var(--ink);
	}

	.arrow {
		font-size: 8px;
		color: var(--accent);
	}

	th.num button {
		text-align: right;
	}

	tbody tr {
		border-bottom: 1px solid var(--line);
	}

	tbody tr:last-child {
		border-bottom: none;
	}

	tbody tr:hover {
		background: var(--panel-2);
	}

	tbody tr.picked {
		background: var(--panel-2);
	}

	td {
		padding: 0 10px;
		height: var(--row);
		vertical-align: middle;
	}

	.pick {
		width: 34px;
		padding-left: 12px;
	}

	.num {
		text-align: right;
	}

	.mono {
		font-family: var(--mono);
		font-size: 12px;
		font-variant-numeric: tabular-nums;
		color: var(--ink-2);
	}

	.quality {
		width: 130px;
	}

	.text {
		max-width: 0;
	}

	/* The whole cell is the edit affordance, so it has to fill the cell and look like
	   text until you interact with it. */
	td .cell {
		display: block;
		width: 100%;
		background: none;
		border: 1px solid transparent;
		border-radius: 3px;
		padding: 2px 4px;
		margin-left: -4px;
		text-align: left;
		cursor: text;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	td .cell:hover {
		border-color: var(--line-strong);
		background: var(--panel);
	}

	td input:not([type='checkbox']) {
		width: 100%;
		background: var(--panel);
		border: 1px solid var(--accent);
		border-radius: 3px;
		padding: 2px 4px;
		margin-left: -4px;
	}

	.empty,
	.foot {
		color: var(--dim);
		font-size: 12px;
	}

	.empty {
		background: var(--panel);
		border: 1px dashed var(--line-strong);
		border-radius: var(--radius);
		padding: 28px;
		text-align: center;
		max-width: 60ch;
		margin: 0 auto;
		line-height: 1.7;
	}

	.foot {
		margin: 10px 2px 0;
	}

	.problem {
		color: var(--alarm);
		background: var(--alarm-bg);
		border-radius: 4px;
		padding: 8px 12px;
		font-size: 12px;
	}

	.save {
		width: 1%;
		white-space: nowrap;
		text-align: right;
	}

	.saved {
		color: var(--dim);
		font-size: 12px;
	}

	.save button,
	.save a {
		background: none;
		cursor: pointer;
		display: inline-block;
		padding: 6px 12px;
		border: 1px solid var(--accent);
		border-radius: 4px;
		color: var(--accent);
		text-decoration: none;
		font-size: 12px;
		font-weight: 600;
	}

	.sr {
		position: absolute;
		width: 1px;
		height: 1px;
		overflow: hidden;
		clip-path: inset(50%);
	}

	@media (max-width: 820px) {
		th:nth-child(5),
		td:nth-child(5),
		th:nth-child(8),
		td:nth-child(8) {
			display: none;
		}
	}

	/* A phone: what the song is, how it is getting on, and the button. */
	@media (max-width: 560px) {
		header {
			padding: 12px;
			gap: 10px;
		}

		.counts {
			gap: 10px;
		}

		.counts .dim {
			display: none;
		}

		main {
			padding: 12px 8px 60px;
		}

		.pick,
		th:nth-child(5),
		td:nth-child(5),
		th:nth-child(6),
		td:nth-child(6),
		th:nth-child(7),
		td:nth-child(7),
		th:nth-child(8),
		td:nth-child(8) {
			display: none;
		}

		td {
			padding: 0 6px;
			height: 44px;
		}

		/* Give the room to the names. */
		th:nth-child(2),
		td:nth-child(2) {
			width: 1%;
			white-space: nowrap;
		}
	}
</style>
