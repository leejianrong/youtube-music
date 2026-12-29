/**
 * One folder on the device this page is open on, through the File System Access API.
 *
 * The browser grants that folder and nothing else. Chrome has it on Android from version
 * 132; elsewhere `canPickFolder` is false and the page offers plain downloads.
 */

export interface FileHandle {
	kind: 'file';
	name: string;
	createWritable(): Promise<WritableStream<Uint8Array>>;
}

export interface FolderHandle {
	kind: 'directory';
	name: string;
	values(): AsyncIterable<FileHandle | FolderHandle>;
	getFileHandle(name: string, options?: { create?: boolean }): Promise<FileHandle>;
	removeEntry(name: string): Promise<void>;
	queryPermission(options: { mode: 'readwrite' }): Promise<PermissionState>;
	requestPermission(options: { mode: 'readwrite' }): Promise<PermissionState>;
}

type Picker = (options: object) => Promise<FolderHandle>;

const AUDIO = /\.(opus|ogg|m4a|mp3|flac|wav|aac)$/i;
const MAX_DEPTH = 4;

/** Paths of the audio files in the folder and its subfolders, in name order. */
export async function listAudio(folder: FolderHandle, depth = 0): Promise<string[]> {
	const found: string[] = [];
	for await (const entry of folder.values()) {
		if (entry.kind === 'file') {
			if (AUDIO.test(entry.name)) found.push(entry.name);
		} else if (depth < MAX_DEPTH && !entry.name.startsWith('.')) {
			const inside = await listAudio(entry, depth + 1);
			found.push(...inside.map((path) => `${entry.name}/${path}`));
		}
	}
	return found.sort((a, b) => a.localeCompare(b, undefined, { numeric: true }));
}

/** A name reduced to what two copies of the same song share. */
function songKey(path: string): string {
	const name = path.slice(path.lastIndexOf('/') + 1);
	// " (1)" is what a browser appends to a second download. The server numbers its own
	// name clashes from (2), so those stay distinct.
	return name.normalize('NFC').replace(/ \(1\)(?=\.[^.]+$)/, '').toLowerCase();
}

/** A test for whether a song, by its server filename, is among the folder's files. */
export function savedIn(files: string[]): (filepath: string | null) => boolean {
	const keys = new Set(files.map(songKey));
	return (filepath) => filepath !== null && keys.has(songKey(filepath));
}

/** Download `url` into the folder. A failed transfer leaves no file behind. */
export async function saveInto(folder: FolderHandle, name: string, url: string): Promise<void> {
	const response = await fetch(url);
	if (!response.ok || !response.body) throw new Error(`The server answered ${response.status}.`);
	const existed = await folder.getFileHandle(name).then(
		() => true,
		() => false
	);
	const file = await folder.getFileHandle(name, { create: true });
	try {
		// The browser writes to a temporary file and swaps it in only when the stream closes.
		await response.body.pipeTo(await file.createWritable());
	} catch (error) {
		if (!existed) await folder.removeEntry(name);
		throw error;
	}
}

export function canPickFolder(): boolean {
	return typeof window !== 'undefined' && 'showDirectoryPicker' in window;
}

/** Ask for a folder. `null` if the picker was dismissed. Needs a tap or click. */
export async function pickFolder(): Promise<FolderHandle | null> {
	const picker = (window as unknown as { showDirectoryPicker: Picker }).showDirectoryPicker;
	try {
		const folder = await picker.call(window, { id: 'ymdl', mode: 'readwrite', startIn: 'music' });
		await remember(folder);
		return folder;
	} catch (error) {
		if (error instanceof DOMException && error.name === 'AbortError') return null;
		throw error;
	}
}

// A folder handle cannot go in localStorage, only IndexedDB.
function store<T>(mode: IDBTransactionMode, act: (s: IDBObjectStore) => IDBRequest): Promise<T> {
	return new Promise((resolve, reject) => {
		const open = indexedDB.open('ymdl', 1);
		open.onupgradeneeded = () => open.result.createObjectStore('handles');
		open.onerror = () => reject(open.error);
		open.onsuccess = () => {
			const db = open.result;
			const transaction = db.transaction('handles', mode);
			const request = act(transaction.objectStore('handles'));
			transaction.oncomplete = () => {
				db.close();
				resolve(request.result as T);
			};
			transaction.onerror = () => {
				db.close();
				reject(transaction.error);
			};
		};
	});
}

async function remember(folder: FolderHandle): Promise<void> {
	await store('readwrite', (s) => s.put(folder, 'folder'));
}

/** The folder chosen on an earlier visit, which may need permission again. */
export async function recallFolder(): Promise<FolderHandle | null> {
	return (await store<FolderHandle | undefined>('readonly', (s) => s.get('folder'))) ?? null;
}
