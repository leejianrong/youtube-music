/** Wire types. These mirror `src/ymdl/schemas.py` — keep the two in step. */

export type Status = 'pending' | 'downloading' | 'done' | 'failed';

export interface Track {
	video_id: string;
	title: string;
	artist: string;
	album: string | null;
	duration_s: number | null;
	status: Status;
	filepath: string | null;
	filesize: number | null;
	codec: string | null;
	bitrate_kbps: number | null;
	attempts: number;
	last_error: string | null;
	added_at: string;
	downloaded_at: string | null;
	/** Whether the file is on disk right now. A `done` row can lose its file. */
	file_present: boolean;
}

export interface SearchResult {
	video_id: string;
	title: string;
	artist: string;
	album: string | null;
	duration_s: number | null;
}

export interface AddResponse {
	added: Track[];
	duplicates: string[];
	failed: { url: string; error: string }[];
}

export interface Stats {
	total: number;
	done: number;
	pending: number;
	failed: number;
	bytes_on_disk: number;
}

export interface TrackUpdate {
	title?: string;
	artist?: string;
	album?: string;
}
