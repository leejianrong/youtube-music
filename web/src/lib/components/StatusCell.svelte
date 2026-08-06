<script lang="ts">
	import type { Track } from '$lib/types';

	let { track }: { track: Track } = $props();

	// A `done` row whose file has gone is the state worth surfacing: it reads as finished
	// everywhere else, and the next sync will quietly fetch it again.
	const missing = $derived(track.status === 'done' && !track.file_present);
	const label = $derived(missing ? 'file gone' : track.status);
	const tone = $derived(
		missing
			? 'warn'
			: track.status === 'done'
				? 'good'
				: track.status === 'failed'
					? 'bad'
					: 'wait'
	);
	const hint = $derived(
		missing
			? 'The row says downloaded but the file is not on disk. The next sync will fetch it again.'
			: track.status === 'failed'
				? (track.last_error ?? 'Download failed')
				: ''
	);
</script>

<span class="status {tone}" title={hint}>
	<span class="dot" aria-hidden="true"></span>{label}
</span>

<style>
	.status {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		font-family: var(--mono);
		font-size: 11px;
		letter-spacing: 0.02em;
		white-space: nowrap;
	}

	.dot {
		width: 6px;
		height: 6px;
		border-radius: 50%;
		flex: none;
	}

	.good {
		color: var(--phosphor);
	}
	.good .dot {
		background: var(--phosphor);
	}

	.wait {
		color: var(--amber);
	}
	/* Hollow while waiting, filled once finished: the dot itself carries the state, so
	   the row still reads correctly without colour. */
	.wait .dot {
		border: 1.5px solid var(--amber);
	}

	.warn {
		color: var(--amber);
	}
	.warn .dot {
		background: var(--amber);
	}

	.bad {
		color: var(--alarm);
	}
	.bad .dot {
		background: var(--alarm);
	}
</style>
