<script lang="ts">
	import { api, ApiError } from '$lib/api';
	import { duration } from '$lib/format';
	import type { SearchResult } from '$lib/types';

	let { onchange }: { onchange: () => void } = $props();

	type Mode = 'search' | 'paste';
	// Search first: it is the path that produces correct tags with no editing, so it
	// should be the one you land on.
	let mode = $state<Mode>('search');

	let query = $state('');
	let results = $state<SearchResult[]>([]);
	let searching = $state(false);
	let searched = $state(false);
	let addedIds = $state<Set<string>>(new Set());

	let pasted = $state('');
	let busy = $state(false);
	let message = $state('');
	let problem = $state('');

	async function runSearch(event: SubmitEvent) {
		event.preventDefault();
		if (!query.trim()) return;
		searching = true;
		problem = '';
		message = '';
		try {
			results = await api.search(query);
			searched = true;
			if (results.length === 0) problem = `Nothing found for “${query}”. Try a different wording.`;
		} catch (error) {
			problem = error instanceof ApiError ? error.message : String(error);
		} finally {
			searching = false;
		}
	}

	async function addResult(result: SearchResult) {
		try {
			await api.addResult(result);
			addedIds = new Set([...addedIds, result.video_id]);
			onchange();
		} catch (error) {
			problem = error instanceof ApiError ? error.message : String(error);
		}
	}

	async function addPasted(event: SubmitEvent) {
		event.preventDefault();
		if (!pasted.trim()) return;
		busy = true;
		problem = '';
		message = '';
		try {
			const report = await api.add(pasted);
			const parts: string[] = [];
			if (report.added.length) parts.push(`Added ${report.added.length}`);
			if (report.duplicates.length) parts.push(`${report.duplicates.length} already here`);
			if (report.failed.length) parts.push(`${report.failed.length} could not be read`);
			message = parts.join(' · ');
			if (report.failed.length) {
				problem = report.failed.map((f) => `${f.url} — ${f.error}`).join('\n');
			}
			if (report.added.length) pasted = '';
			onchange();
		} catch (error) {
			problem = error instanceof ApiError ? error.message : String(error);
		} finally {
			busy = false;
		}
	}

	async function importFile(event: Event) {
		const input = event.currentTarget as HTMLInputElement;
		const file = input.files?.[0];
		if (!file) return;
		pasted = await file.text();
		mode = 'paste';
		input.value = '';
	}
</script>

<section class="add">
	<div class="tabs" role="tablist" aria-label="How to add songs">
		<button
			role="tab"
			aria-selected={mode === 'search'}
			class:active={mode === 'search'}
			onclick={() => (mode = 'search')}>Search</button
		>
		<button
			role="tab"
			aria-selected={mode === 'paste'}
			class:active={mode === 'paste'}
			onclick={() => (mode = 'paste')}>Paste links</button
		>
		<label class="import">
			Import a file
			<input type="file" accept=".txt,.csv,text/plain" onchange={importFile} />
		</label>
	</div>

	{#if mode === 'search'}
		<form onsubmit={runSearch}>
			<input
				type="search"
				bind:value={query}
				placeholder="Artist and song name"
				aria-label="Search YouTube Music"
			/>
			<button type="submit" class="primary" disabled={searching || !query.trim()}>
				{searching ? 'Searching…' : 'Search'}
			</button>
		</form>

		{#if results.length}
			<ul class="results">
				{#each results as result (result.video_id)}
					<li>
						<span class="r-artist">{result.artist}</span>
						<span class="r-title">{result.title}</span>
						<span class="r-album">{result.album ?? ''}</span>
						<span class="r-len">{duration(result.duration_s)}</span>
						{#if addedIds.has(result.video_id)}
							<span class="r-added">Added</span>
						{:else}
							<button onclick={() => addResult(result)}>Add</button>
						{/if}
					</li>
				{/each}
			</ul>
		{:else if searched && !searching && !problem}
			<p class="hint">No results.</p>
		{:else if !searched}
			<p class="hint">
				Searches YouTube Music, which returns the artist, title and album as separate fields — so
				these arrive tagged correctly with nothing to fix.
			</p>
		{/if}
	{:else}
		<form onsubmit={addPasted}>
			<textarea
				bind:value={pasted}
				rows="4"
				placeholder="One link per line. Playlist links expand into every song.&#10;# lines starting with a hash are ignored"
				aria-label="Links to add"
			></textarea>
			<button type="submit" class="primary" disabled={busy || !pasted.trim()}>
				{busy ? 'Reading…' : 'Add'}
			</button>
		</form>
	{/if}

	{#if message}<p class="ok">{message}</p>{/if}
	{#if problem}<pre class="bad">{problem}</pre>{/if}
</section>

<style>
	.add {
		background: var(--panel);
		border: 1px solid var(--line);
		border-radius: var(--radius);
		padding: 12px 14px 14px;
		margin-bottom: 14px;
	}

	.tabs {
		display: flex;
		align-items: center;
		gap: 4px;
		margin-bottom: 10px;
	}

	.tabs button {
		background: none;
		border: none;
		padding: 4px 10px;
		border-radius: 4px;
		color: var(--dim);
		cursor: pointer;
		font-size: 13px;
	}

	.tabs button.active {
		background: var(--panel-2);
		color: var(--ink);
		font-weight: 600;
	}

	.import {
		margin-left: auto;
		font-size: 12px;
		color: var(--dim);
		cursor: pointer;
		text-decoration: underline;
		text-underline-offset: 3px;
	}

	.import input {
		display: none;
	}

	form {
		display: flex;
		gap: 8px;
		align-items: flex-start;
	}

	input[type='search'],
	textarea {
		flex: 1;
		background: var(--panel-2);
		border: 1px solid var(--line);
		border-radius: 4px;
		padding: 7px 10px;
		resize: vertical;
	}

	textarea {
		font-family: var(--mono);
		font-size: 12px;
		line-height: 1.6;
	}

	button.primary {
		background: var(--accent);
		color: #fff;
		border: none;
		border-radius: 4px;
		padding: 7px 16px;
		cursor: pointer;
		font-weight: 600;
		white-space: nowrap;
	}

	button.primary:disabled {
		opacity: 0.45;
		cursor: default;
	}

	.results {
		list-style: none;
		margin: 10px 0 0;
		padding: 0;
		border-top: 1px solid var(--line);
	}

	.results li {
		display: grid;
		grid-template-columns: minmax(0, 1fr) minmax(0, 1.4fr) minmax(0, 1fr) auto auto;
		gap: 12px;
		align-items: center;
		padding: 6px 2px;
		border-bottom: 1px solid var(--line);
	}

	.r-artist {
		font-weight: 600;
	}

	.r-artist,
	.r-title,
	.r-album {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.r-album,
	.r-len {
		color: var(--dim);
		font-size: 12px;
	}

	.r-len {
		font-family: var(--mono);
		font-variant-numeric: tabular-nums;
	}

	.results button {
		background: var(--panel-2);
		border: 1px solid var(--line-strong);
		border-radius: 4px;
		padding: 3px 12px;
		cursor: pointer;
	}

	.results button:hover {
		border-color: var(--accent);
		color: var(--accent);
	}

	.r-added {
		color: var(--phosphor);
		font-size: 12px;
		font-family: var(--mono);
	}

	.hint {
		color: var(--dim);
		font-size: 12px;
		margin: 10px 0 0;
		max-width: 62ch;
	}

	.ok {
		color: var(--phosphor);
		font-size: 12px;
		margin: 10px 0 0;
	}

	.bad {
		color: var(--alarm);
		background: var(--alarm-bg);
		border-radius: 4px;
		padding: 8px 10px;
		font-size: 12px;
		margin: 10px 0 0;
		white-space: pre-wrap;
		font-family: var(--mono);
	}

	@media (max-width: 700px) {
		/* Title over artist on the left, one button on the right. */
		.results li {
			grid-template-columns: minmax(0, 1fr) auto;
			gap: 0 12px;
		}
		.r-artist,
		.r-title {
			grid-column: 1;
		}
		.r-artist {
			grid-row: 2;
			font-weight: 400;
			color: var(--dim);
			font-size: 12px;
		}
		.r-title {
			grid-row: 1;
			font-weight: 600;
		}
		.results button,
		.r-added {
			grid-column: 2;
			grid-row: 1 / span 2;
		}
		.results button {
			padding: 8px 16px;
		}
		.r-album,
		.r-len {
			display: none;
		}
	}
</style>
