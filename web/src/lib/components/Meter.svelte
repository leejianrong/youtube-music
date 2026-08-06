<script lang="ts">
	/**
	 * The bitrate meter — the one piece of this interface that is not generic.
	 *
	 * This project exists to avoid degrading audio, and the way that promise fails is
	 * silent: a transcoded file plays fine, reports its codec as `opus`, and reads as
	 * healthy in every column. The only tell is a bitrate well under YouTube's best
	 * stream. So the number gets a bar, a tick at the healthy mark, and a red state
	 * below the threshold the downloader itself warns at.
	 */
	import { HEALTHY_KBPS, LOW_KBPS, METER_MAX, meterFraction } from '$lib/table';

	let { kbps, codec }: { kbps: number | null; codec: string | null } = $props();

	const low = $derived(kbps !== null && kbps < LOW_KBPS);
	const fraction = $derived(kbps === null ? 0 : meterFraction(kbps));
	const label = $derived(
		kbps === null
			? ''
			: low
				? `${codec ?? 'audio'} at ${kbps} kbps — below ${LOW_KBPS}, so this was probably re-encoded rather than copied`
				: `${codec ?? 'audio'} at ${kbps} kbps`
	);
</script>

{#if kbps !== null}
	<div class="meter" class:low title={label}>
		<div class="track">
			<div class="fill" style:width="{fraction * 100}%"></div>
			<div class="tick" style:left="{(HEALTHY_KBPS / METER_MAX) * 100}%"></div>
		</div>
		<span class="value">{kbps}k</span>
	</div>
{:else}
	<span class="empty">—</span>
{/if}

<style>
	.meter {
		display: flex;
		align-items: center;
		gap: 8px;
	}

	.track {
		position: relative;
		flex: 1;
		min-width: 42px;
		height: 6px;
		background: var(--panel-2);
		border: 1px solid var(--line);
		border-radius: 2px;
		overflow: hidden;
	}

	.fill {
		height: 100%;
		background: var(--phosphor);
	}

	/* Where YouTube's best Opus stream lands. A bar short of this mark is the signal. */
	.tick {
		position: absolute;
		top: -1px;
		bottom: -1px;
		width: 1px;
		background: var(--line-strong);
	}

	.value {
		font-family: var(--mono);
		font-size: 11px;
		font-variant-numeric: tabular-nums;
		color: var(--ink-2);
		min-width: 34px;
		text-align: right;
	}

	.low .fill {
		background: var(--alarm);
	}

	.low .value {
		color: var(--alarm);
		font-weight: 600;
	}

	.empty {
		color: var(--dim);
		font-family: var(--mono);
		font-size: 11px;
	}
</style>
