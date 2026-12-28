/** Display formatting. Pure functions, unit-tested. */

export function duration(seconds: number | null): string {
	if (!seconds || seconds < 0) return '';
	const total = Math.round(seconds);
	const s = total % 60;
	const m = Math.floor(total / 60) % 60;
	const h = Math.floor(total / 3600);
	const pad = (n: number) => String(n).padStart(2, '0');
	return h > 0 ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`;
}

export function filesize(bytes: number | null): string {
	if (!bytes) return '';
	if (bytes < 1000) return `${bytes} B`;
	const mb = bytes / 1_000_000;
	// Songs cluster between 2 and 12 MB, so one decimal is the useful resolution and
	// anything under a megabyte is a rounding error worth showing as such.
	return mb < 1 ? `${Math.round(bytes / 1000)} kB` : `${mb.toFixed(1)} MB`;
}

export function totalSize(bytes: number): string {
	if (bytes < 1_000_000_000) return `${(bytes / 1_000_000).toFixed(0)} MB`;
	return `${(bytes / 1_000_000_000).toFixed(2)} GB`;
}

/** `2026-08-06T12:00:00Z` -> `6 Aug`, or `6 Aug 2025` once the year differs. */
export function shortDate(iso: string | null): string {
	if (!iso) return '';
	const date = new Date(iso);
	if (Number.isNaN(date.getTime())) return '';
	const sameYear = date.getFullYear() === new Date().getFullYear();
	return date.toLocaleDateString(undefined, {
		day: 'numeric',
		month: 'short',
		...(sameYear ? {} : { year: 'numeric' })
	});
}
