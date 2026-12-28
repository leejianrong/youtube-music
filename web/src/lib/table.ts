/**
 * Sorting and filtering, as pure functions over an array.
 *
 * Written by hand rather than pulled from a table library specifically so this logic can
 * be unit-tested without mounting a component — see ADR 0005. The whole feature set is
 * below, and it is small.
 */

import type { Status, Track } from './types';

export type SortKey =
	| 'artist'
	| 'title'
	| 'album'
	| 'status'
	| 'duration_s'
	| 'bitrate_kbps'
	| 'filesize'
	| 'added_at';

export type SortDirection = 'asc' | 'desc';

export interface Sort {
	key: SortKey;
	direction: SortDirection;
}

export type StatusFilter = Status | 'all' | 'needs-download';

/** Rows the next `ymdl sync` would fetch: never downloaded, failed, or lost its file. */
export function needsDownload(track: Track): boolean {
	if (track.status === 'done') return !track.file_present;
	return true;
}

export function matchesStatus(track: Track, filter: StatusFilter): boolean {
	if (filter === 'all') return true;
	if (filter === 'needs-download') return needsDownload(track);
	return track.status === filter;
}

export function matchesQuery(track: Track, query: string): boolean {
	const q = query.trim().toLowerCase();
	if (!q) return true;
	// Every term must appear somewhere, so "daft world" finds "Daft Punk - Around the
	// World" without the words having to be adjacent or in order.
	const haystack = [track.artist, track.title, track.album ?? '', track.video_id]
		.join(' ')
		.toLowerCase();
	return q.split(/\s+/).every((term) => haystack.includes(term));
}

const STATUS_ORDER: Record<Status, number> = {
	failed: 0,
	downloading: 1,
	pending: 2,
	done: 3
};

function sortValue(track: Track, key: SortKey): string | number {
	switch (key) {
		case 'status':
			// Sorted by how much attention the row wants, not alphabetically: failures
			// first, finished last. Alphabetical would bury failures in the middle.
			return STATUS_ORDER[track.status];
		case 'duration_s':
			return track.duration_s ?? -1;
		case 'bitrate_kbps':
			return track.bitrate_kbps ?? -1;
		case 'filesize':
			return track.filesize ?? -1;
		case 'added_at':
			return track.added_at;
		default:
			return (track[key] ?? '').toString().toLowerCase();
	}
}

export function compareTracks(a: Track, b: Track, sort: Sort): number {
	const left = sortValue(a, sort.key);
	const right = sortValue(b, sort.key);

	let result: number;
	if (typeof left === 'number' && typeof right === 'number') {
		result = left - right;
	} else {
		result = String(left).localeCompare(String(right), undefined, { numeric: true });
	}

	// Stable tiebreak so rows never shuffle between renders when the key ties, which
	// would otherwise make the table jump around while you are reading it.
	if (result === 0) result = a.video_id.localeCompare(b.video_id);
	return sort.direction === 'asc' ? result : -result;
}

export function visibleTracks(
	tracks: Track[],
	options: { query: string; status: StatusFilter; sort: Sort }
): Track[] {
	return tracks
		.filter((t) => matchesStatus(t, options.status) && matchesQuery(t, options.query))
		.sort((a, b) => compareTracks(a, b, options.sort));
}

/** Clicking the active column flips direction; a new column starts fresh. */
export function nextSort(current: Sort, key: SortKey): Sort {
	if (current.key !== key) {
		// Text reads best A-Z; quantities and dates read best largest-first.
		const numeric = ['duration_s', 'bitrate_kbps', 'filesize', 'added_at'].includes(key);
		return { key, direction: numeric ? 'desc' : 'asc' };
	}
	return { key, direction: current.direction === 'asc' ? 'desc' : 'asc' };
}

/**
 * Where a bitrate sits on the quality meter, as a 0..1 fraction.
 *
 * The scale runs to 192 so that YouTube's best Opus stream (about 130 kbps) lands around
 * two thirds, leaving visible headroom rather than pinning the bar full.
 */
export const HEALTHY_KBPS = 128;
export const LOW_KBPS = 100;
export const METER_MAX = 192;

export function meterFraction(kbps: number): number {
	return Math.max(0, Math.min(1, kbps / METER_MAX));
}

/** Below `LOW_KBPS` an Opus file is not a copy of YouTube's best stream. See ADR 0001. */
export function isSuspiciouslyLow(track: Track): boolean {
	return track.bitrate_kbps !== null && track.bitrate_kbps < LOW_KBPS;
}

/** Whether there is a finished file the browser can save. */
export function canSave(track: Track): boolean {
	return track.status === 'done' && track.file_present;
}

/** Whether the server is still working on anything, so the page should keep looking. */
export function inFlight(tracks: Track[]): boolean {
	return tracks.some((t) => t.status === 'pending' || t.status === 'downloading');
}
