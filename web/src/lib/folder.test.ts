import { afterEach, describe, expect, it, vi } from 'vitest';

import { listAudio, saveInto, savedIn, type FileHandle, type FolderHandle } from './folder';

function folder(name: string, files: Map<string, string>, subfolders: FolderHandle[] = []) {
	const file = (fileName: string): FileHandle => ({
		kind: 'file',
		name: fileName,
		createWritable: async () => {
			let text = '';
			return new WritableStream<Uint8Array>({
				write: (chunk) => void (text += new TextDecoder().decode(chunk)),
				close: () => void files.set(fileName, text)
			});
		}
	});
	return {
		kind: 'directory',
		name,
		async *values() {
			for (const fileName of files.keys()) yield file(fileName);
			yield* subfolders;
		},
		async getFileHandle(fileName: string, options?: { create?: boolean }) {
			if (!files.has(fileName)) {
				if (!options?.create) throw new Error('NotFoundError');
				files.set(fileName, '');
			}
			return file(fileName);
		},
		removeEntry: async (fileName: string) => void files.delete(fileName),
		queryPermission: async () => 'granted' as const,
		requestPermission: async () => 'granted' as const
	} satisfies FolderHandle;
}

afterEach(() => vi.unstubAllGlobals());

describe('listAudio', () => {
	it('lists audio in the folder and its subfolders, and nothing else', async () => {
		const albums = folder('Albums', new Map([['b.mp3', '']]));
		const hidden = folder('.trash', new Map([['gone.opus', '']]));
		const music = folder(
			'Music',
			new Map([
				['c.opus', ''],
				['cover.jpg', '']
			]),
			[albums, hidden]
		);

		expect(await listAudio(music)).toEqual(['Albums/b.mp3', 'c.opus']);
	});
});

describe('savedIn', () => {
	it('finds a song wherever it sits, including as a second download', () => {
		const saved = savedIn(['Albums/Mac Miller - Cinderella.opus', 'Dre - Still (1).opus']);

		expect(saved('Mac Miller - Cinderella.opus')).toBe(true);
		expect(saved('Dre - Still.opus')).toBe(true);
		expect(saved('Mac Miller - Congratulations.opus')).toBe(false);
		expect(saved(null)).toBe(false);
	});

	it('keeps the server’s numbered songs apart', () => {
		expect(savedIn(['Song (2).opus'])('Song.opus')).toBe(false);
	});
});

describe('saveInto', () => {
	it('writes the downloaded bytes into the folder', async () => {
		vi.stubGlobal('fetch', async () => new Response('audio'));
		const files = new Map<string, string>();

		await saveInto(folder('Music', files), 'a.opus', '/file');

		expect(files.get('a.opus')).toBe('audio');
	});

	it('leaves no file behind when the transfer breaks', async () => {
		vi.stubGlobal(
			'fetch',
			async () =>
				new Response(new ReadableStream({ start: (c) => c.error(new Error('lost signal')) }))
		);
		const files = new Map<string, string>();

		await expect(saveInto(folder('Music', files), 'a.opus', '/file')).rejects.toThrow(
			'lost signal'
		);
		expect(files.size).toBe(0);
	});

	it('creates nothing when the server has no such file', async () => {
		vi.stubGlobal('fetch', async () => new Response('no', { status: 404 }));
		const files = new Map<string, string>();

		await expect(saveInto(folder('Music', files), 'a.opus', '/file')).rejects.toThrow('404');
		expect(files.size).toBe(0);
	});
});
