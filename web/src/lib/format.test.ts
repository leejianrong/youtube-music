import { describe, expect, it } from 'vitest';
import { duration, filesize, shortDate, totalSize } from './format';

describe('duration', () => {
	it('formats minutes and seconds with a padded seconds field', () => {
		expect(duration(221)).toBe('3:41');
		expect(duration(65)).toBe('1:05');
	});

	it('adds an hours field only when needed', () => {
		expect(duration(3661)).toBe('1:01:01');
		expect(duration(600)).toBe('10:00');
	});

	it('renders nothing for missing or nonsense values', () => {
		expect(duration(null)).toBe('');
		expect(duration(0)).toBe('');
		expect(duration(-5)).toBe('');
	});
});

describe('filesize', () => {
	it('uses one decimal megabyte, the resolution songs actually vary at', () => {
		expect(filesize(4_200_000)).toBe('4.2 MB');
	});

	it('drops to kilobytes below a megabyte', () => {
		expect(filesize(512_000)).toBe('512 kB');
	});

	it('renders nothing when the size is unknown', () => {
		expect(filesize(null)).toBe('');
		expect(filesize(0)).toBe('');
	});
});

describe('totalSize', () => {
	it('shows whole megabytes for a small library', () => {
		expect(totalSize(524_000_000)).toBe('524 MB');
	});

	it('switches to gigabytes once it passes one', () => {
		expect(totalSize(2_400_000_000)).toBe('2.40 GB');
	});
});

describe('shortDate', () => {
	it('renders nothing for null or unparseable input', () => {
		expect(shortDate(null)).toBe('');
		expect(shortDate('not a date')).toBe('');
	});

	it('renders something for a valid timestamp', () => {
		// Deliberately not asserting the exact string: it is locale-dependent, and
		// pinning it would make the test fail on a machine with different settings.
		expect(shortDate('2026-08-06T12:00:00Z')).not.toBe('');
	});
});
