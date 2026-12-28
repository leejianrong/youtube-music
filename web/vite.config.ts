import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vite';

// The API this frontend talks to during development. In production the built assets are
// served by that same FastAPI app, so the origin matches and no proxy is involved.
const API = 'http://127.0.0.1:8080';

export default defineConfig({
	plugins: [
		sveltekit({
			compilerOptions: {
				runes: ({ filename }) =>
					filename.split(/[/\\]/).includes('node_modules') ? undefined : true
			},

			// Static output, served by FastAPI from web/build. `fallback` makes it a
			// single-page app: there is one route, and the server hands index.html to
			// anything it does not recognise.
			adapter: adapter({ fallback: 'index.html', strict: false })
		})
	],
	server: {
		proxy: {
			'/api': { target: API, changeOrigin: true },
			'/healthz': { target: API, changeOrigin: true }
		}
	}
});
