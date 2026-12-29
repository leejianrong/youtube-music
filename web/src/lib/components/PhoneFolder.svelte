<script lang="ts">
	import { canPickFolder, listAudio, pickFolder, recallFolder, type FolderHandle } from '$lib/folder';

	// `folder` and `files` are set only while the browser lets us into the folder.
	let {
		folder = $bindable(),
		files = $bindable()
	}: { folder: FolderHandle | null; files: string[] } = $props();

	const supported = canPickFolder();
	let remembered = $state<FolderHandle | null>(null);
	let problem = $state('');

	async function open(chosen: FolderHandle) {
		files = await listAudio(chosen);
		folder = chosen;
		remembered = chosen;
		problem = '';
	}

	async function attempt(action: () => Promise<void>) {
		try {
			await action();
		} catch (error) {
			folder = null;
			files = [];
			problem = `Cannot open the folder: ${error instanceof Error ? error.message : error}`;
		}
	}

	const choose = () =>
		attempt(async () => {
			const chosen = await pickFolder();
			if (chosen) await open(chosen);
		});

	const reconnect = () =>
		attempt(async () => {
			if (!remembered) return;
			if ((await remembered.requestPermission({ mode: 'readwrite' })) === 'granted')
				await open(remembered);
		});

	$effect(() => {
		if (!supported) return;
		attempt(async () => {
			remembered = await recallFolder();
			if ((await remembered?.queryPermission({ mode: 'readwrite' })) === 'granted')
				await open(remembered!);
		});
		// Files can change while you are in another app.
		const refresh = () => {
			if (document.visibilityState === 'visible' && folder) attempt(() => open(folder!));
		};
		document.addEventListener('visibilitychange', refresh);
		return () => document.removeEventListener('visibilitychange', refresh);
	});
</script>

<section>
	{#if !supported}
		<p>
			This browser cannot open a folder, so Save makes an ordinary download. Chrome can, on
			Android and on a computer.
		</p>
	{:else if folder}
		<details>
			<summary><b>{folder.name}</b> · {files.length} audio file{files.length === 1 ? '' : 's'}</summary>
			{#if files.length}
				<ul>
					{#each files as file (file)}
						<li>{file}</li>
					{/each}
				</ul>
			{:else}
				<p>No audio in this folder yet.</p>
			{/if}
		</details>
		<button onclick={choose}>Change</button>
	{:else if remembered}
		<p>Allow access to <b>{remembered.name}</b> to see what you have saved.</p>
		<button onclick={reconnect}>Allow</button>
		<button onclick={choose}>Change</button>
	{:else}
		<p>Pick your music folder to save straight into it and see what you already have.</p>
		<button onclick={choose}>Choose folder</button>
	{/if}
	{#if problem}
		<p class="problem">{problem}</p>
	{/if}
</section>

<style>
	section {
		display: flex;
		flex-wrap: wrap;
		align-items: flex-start;
		gap: 8px;
		background: var(--panel);
		border: 1px solid var(--line);
		border-radius: var(--radius);
		padding: 10px 12px;
		margin-bottom: 10px;
		font-size: 12px;
	}

	p,
	details {
		flex: 1;
		min-width: 180px;
		margin: 0;
		line-height: 24px;
	}

	summary {
		cursor: pointer;
	}

	ul {
		max-height: 40vh;
		overflow-y: auto;
		margin: 4px 0 0;
		padding-left: 18px;
		overflow-wrap: anywhere;
	}

	button {
		background: var(--panel);
		border: 1px solid var(--line-strong);
		border-radius: 4px;
		padding: 4px 10px;
		cursor: pointer;
		font-size: 12px;
	}

	.problem {
		flex-basis: 100%;
		color: var(--alarm);
	}
</style>
