/**
 * Sorting and filtering.
 *
 * This is the payoff for hand-rolling the table (ADR 0005): the logic is plain functions
 * over an array, so it is tested without mounting a component, starting a browser or
 * standing up a DOM.
 */

import { describe, expect, it } from 'vitest';
import {
	compareTracks,
	isSuspiciouslyLow,
	matchesQuery,
	matchesStatus,
	meterFraction,
	needsDownload,
	nextSort,
	visibleTracks,
	type Sort
, canSave, inFlight } from './table';
import type { Track } from './types';

function track(overrides: Partial<Track> = {}): Track {
	return {
		video_id: 'aaaaaaaaaaa',
		title: 'Test Track',
		artist: 'Test Artist',
		album: null,
		duration_s: 210,
		status: 'pending',
		filepath: null,
		filesize: null,
		codec: null,
		bitrate_kbps: null,
		attempts: 0,
		last_error: null,
		added_at: '2026-01-01T12:00:00Z',
		downloaded_at: null,
		file_present: false,
		...overrides
	};
}

const done = track({
	video_id: 'ddddddddddd',
	status: 'done',
	file_present: true,
	filesize: 4_000_000,
	bitrate_kbps: 129,
	codec: 'opus'
});

describe('needsDownload', () => {
	it('includes rows never downloaded', () => {
		expect(needsDownload(track({ status: 'pending' }))).toBe(true);
	});

	it('includes failed rows', () => {
		expect(needsDownload(track({ status: 'failed' }))).toBe(true);
	});

	it('excludes finished rows whose file is present', () => {
		expect(needsDownload(done)).toBe(false);
	});

	it('includes a finished row whose file has gone', () => {
		// The case the status column alone cannot show: reads as done, will be refetched.
		expect(needsDownload({ ...done, file_present: false })).toBe(true);
	});
});

describe('matchesStatus', () => {
	it('passes everything through for "all"', () => {
		expect(matchesStatus(done, 'all')).toBe(true);
	});

	it('matches an exact status', () => {
		expect(matchesStatus(done, 'done')).toBe(true);
		expect(matchesStatus(done, 'failed')).toBe(false);
	});

	it('"needs-download" is not the same as "pending"', () => {
		const lost = { ...done, file_present: false };
		expect(matchesStatus(lost, 'pending')).toBe(false);
		expect(matchesStatus(lost, 'needs-download')).toBe(true);
	});
});

describe('matchesQuery', () => {
	const daft = track({ artist: 'Daft Punk', title: 'Around the World', album: 'Homework' });

	it('matches an empty query', () => {
		expect(matchesQuery(daft, '   ')).toBe(true);
	});

	it('is case insensitive', () => {
		expect(matchesQuery(daft, 'DAFT')).toBe(true);
	});

	it('searches artist, title, album and id', () => {
		expect(matchesQuery(daft, 'homework')).toBe(true);
		expect(matchesQuery(daft, daft.video_id)).toBe(true);
	});

	it('requires every term but not in order or adjacent', () => {
		expect(matchesQuery(daft, 'world daft')).toBe(true);
		expect(matchesQuery(daft, 'daft nonsense')).toBe(false);
	});

	it('tolerates a null album', () => {
		expect(matchesQuery(track({ album: null }), 'test')).toBe(true);
	});
});

describe('compareTracks', () => {
	const asc: Sort = { key: 'artist', direction: 'asc' };

	it('sorts text case insensitively', () => {
		const a = track({ video_id: '1', artist: 'apple' });
		const b = track({ video_id: '2', artist: 'Banana' });
		expect(compareTracks(a, b, asc)).toBeLessThan(0);
	});

	it('reverses for descending', () => {
		const a = track({ video_id: '1', artist: 'apple' });
		const b = track({ video_id: '2', artist: 'Banana' });
		expect(compareTracks(a, b, { key: 'artist', direction: 'desc' })).toBeGreaterThan(0);
	});

	it('orders status by how much attention it wants, not alphabetically', () => {
		// Alphabetically "done" precedes "failed"; failures must come first instead.
		const failed = track({ video_id: '1', status: 'failed' });
		const finished = track({ video_id: '2', status: 'done' });
		expect(compareTracks(failed, finished, { key: 'status', direction: 'asc' })).toBeLessThan(0);
	});

	it('sorts missing numbers below real ones rather than throwing', () => {
		const known = track({ video_id: '1', bitrate_kbps: 129 });
		const unknown = track({ video_id: '2', bitrate_kbps: null });
		expect(compareTracks(unknown, known, { key: 'bitrate_kbps', direction: 'asc' })).toBeLessThan(
			0
		);
	});

	it('breaks ties stably so rows do not shuffle between renders', () => {
		const a = track({ video_id: 'aaa', artist: 'Same' });
		const b = track({ video_id: 'bbb', artist: 'Same' });
		expect(compareTracks(a, b, asc)).toBeLessThan(0);
		expect(compareTracks(b, a, asc)).toBeGreaterThan(0);
	});
});

describe('visibleTracks', () => {
	it('filters and sorts together', () => {
		const list = [
			track({ video_id: '1', artist: 'Zed', status: 'done', file_present: true }),
			track({ video_id: '2', artist: 'Alpha', status: 'done', file_present: true }),
			track({ video_id: '3', artist: 'Mid', status: 'pending' })
		];

		const result = visibleTracks(list, {
			query: '',
			status: 'done',
			sort: { key: 'artist', direction: 'asc' }
		});

		expect(result.map((t) => t.artist)).toEqual(['Alpha', 'Zed']);
	});

	it('does not mutate the input array', () => {
		// The page holds `tracks` in state; sorting in place would reorder it under Svelte
		// and desynchronise the keyed each block.
		const list = [track({ video_id: 'b', artist: 'B' }), track({ video_id: 'a', artist: 'A' })];
		const before = list.map((t) => t.video_id);

		visibleTracks(list, { query: '', status: 'all', sort: { key: 'artist', direction: 'asc' } });

		expect(list.map((t) => t.video_id)).toEqual(before);
	});
});

describe('nextSort', () => {
	it('flips direction when the same column is clicked again', () => {
		expect(nextSort({ key: 'artist', direction: 'asc' }, 'artist')).toEqual({
			key: 'artist',
			direction: 'desc'
		});
	});

	it('starts text columns ascending', () => {
		expect(nextSort({ key: 'filesize', direction: 'asc' }, 'artist').direction).toBe('asc');
	});

	it('starts quantities descending, because largest-first is the useful reading', () => {
		expect(nextSort({ key: 'artist', direction: 'asc' }, 'filesize').direction).toBe('desc');
		expect(nextSort({ key: 'artist', direction: 'asc' }, 'added_at').direction).toBe('desc');
	});
});

describe('the quality meter', () => {
	it('clamps to the 0..1 range', () => {
		expect(meterFraction(0)).toBe(0);
		expect(meterFraction(10_000)).toBe(1);
	});

	it('puts YouTube’s best Opus stream below full scale, leaving headroom', () => {
		const healthy = meterFraction(129);
		expect(healthy).toBeGreaterThan(0.5);
		expect(healthy).toBeLessThan(0.8);
	});

	it('flags a bitrate too low to be a copy of the best stream', () => {
		// The shape a transcode leaves behind. See ADR 0001.
		expect(isSuspiciouslyLow(track({ bitrate_kbps: 95 }))).toBe(true);
		expect(isSuspiciouslyLow(track({ bitrate_kbps: 129 }))).toBe(false);
	});

	it('does not flag a row that has no bitrate yet', () => {
		expect(isSuspiciouslyLow(track({ bitrate_kbps: null }))).toBe(false);
	});
});

describe('saving and waiting', () => {
	const row = (status: string, file_present: boolean) => ({ status, file_present }) as Track;

	it('offers Save only for a finished file that is still there', () => {
		expect(canSave(row('done', true))).toBe(true);
		expect(canSave(row('done', false))).toBe(false);
		expect(canSave(row('downloading', false))).toBe(false);
	});

	it('keeps looking only while the server has work', () => {
		expect(inFlight([row('done', true), row('pending', false)])).toBe(true);
		expect(inFlight([row('done', true), row('failed', false)])).toBe(false);
	});
});
