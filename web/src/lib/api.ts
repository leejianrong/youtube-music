/** Typed client for the FastAPI endpoints in `src/ymdl/api.py`. */

import type { AddResponse, SearchResult, Stats, Track, TrackUpdate } from './types';

export class ApiError extends Error {
	constructor(
		public readonly status: number,
		message: string
	) {
		super(message);
	}
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
	let response: Response;
	try {
		response = await fetch(path, {
			...init,
			headers: init?.body ? { 'Content-Type': 'application/json', ...init?.headers } : init?.headers
		});
	} catch {
		// A dead server is the most likely failure for a local tool, and "Failed to fetch"
		// does not tell you to go and start it.
		throw new ApiError(0, 'Cannot reach the ymdl server. Is `make up` still running?');
	}

	if (response.status === 204) return undefined as T;

	if (!response.ok) {
		throw new ApiError(response.status, await errorMessage(response));
	}
	return (await response.json()) as T;
}

async function errorMessage(response: Response): Promise<string> {
	try {
		const body = await response.json();
		const detail = body?.detail;
		if (typeof detail === 'string') return detail;
		// FastAPI validation errors arrive as a list of per-field objects; the first
		// one's message is the useful part.
		if (Array.isArray(detail) && detail[0]?.msg) return String(detail[0].msg);
	} catch {
		// Fall through to the status text.
	}
	return `${response.status} ${response.statusText}`;
}

export const api = {
	tracks: () => request<Track[]>('/api/tracks'),

	stats: () => request<Stats>('/api/stats'),

	add: (text: string) =>
		request<AddResponse>('/api/tracks', {
			method: 'POST',
			body: JSON.stringify({ text })
		}),

	search: (query: string, limit = 8) =>
		request<SearchResult[]>(
			`/api/search?q=${encodeURIComponent(query)}&limit=${encodeURIComponent(limit)}`
		),

	addResult: (result: SearchResult) =>
		request<Track>('/api/tracks/from-search', {
			method: 'POST',
			body: JSON.stringify(result)
		}),

	fileUrl: (videoId: string) => `/api/tracks/${encodeURIComponent(videoId)}/file`,

	update: (videoId: string, changes: TrackUpdate) =>
		request<Track>(`/api/tracks/${encodeURIComponent(videoId)}`, {
			method: 'PATCH',
			body: JSON.stringify(changes)
		}),

	reset: (videoId: string) =>
		request<Track>(`/api/tracks/${encodeURIComponent(videoId)}/reset`, { method: 'POST' }),

	remove: (videoId: string, deleteFile: boolean) =>
		request<void>(
			`/api/tracks/${encodeURIComponent(videoId)}?delete_file=${deleteFile ? 'true' : 'false'}`,
			{ method: 'DELETE' }
		)
};
