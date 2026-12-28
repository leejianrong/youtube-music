import { defineConfig } from 'vitest/config';

// Standalone rather than a `test` block inside vite.config.ts: the tested modules are
// plain TypeScript, so loading the SvelteKit plugin to run them would cost startup time
// for nothing. It also keeps `test` off Vite's own config type, which does not accept it.
export default defineConfig({
	test: {
		include: ['src/**/*.test.ts'],
		environment: 'node'
	}
});
