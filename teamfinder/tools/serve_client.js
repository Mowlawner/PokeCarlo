// Static HTTP server for the self-hosted Pokemon Showdown client (dependency-free).
// usage: node tools/serve_client.js <client dir> <port> [bind address, default 0.0.0.0]
// The client is the `play.pokemonshowdown.com` folder of the pokemon-showdown-client checkout, built with `node build`.
const http = require('http');
const fs = require('fs');
const path = require('path');

const [clientDir, portArg, bind = '0.0.0.0'] = process.argv.slice(2);
if (!clientDir || !portArg) {
	console.error('usage: node serve_client.js <client dir> <port> [bind]');
	process.exit(2);
}
const root = path.resolve(clientDir, 'play.pokemonshowdown.com');
if (!fs.existsSync(path.join(root, 'testclient-new.html'))) {
	console.error(`no built client in ${root} (run \`node build\` in the client checkout)`);
	process.exit(1);
}
const TYPES = {
	'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
	'.json': 'application/json', '.png': 'image/png', '.gif': 'image/gif', '.jpg': 'image/jpeg', '.ico': 'image/x-icon',
	'.svg': 'image/svg+xml', '.mp3': 'audio/mpeg', '.ogg': 'audio/ogg', '.wav': 'audio/wav', '.webmanifest': 'application/manifest+json',
	'.woff': 'font/woff', '.woff2': 'font/woff2', '.txt': 'text/plain; charset=utf-8', '.map': 'application/json',
};

// Browsers only expose crypto.randomUUID in secure contexts (https or localhost); over plain http on a LAN address the
// client crashes at start-up without it, so html pages get a polyfill before any other script.
const POLYFILL = '<script>if(!(window.crypto&&crypto.randomUUID)){crypto.randomUUID=function(){var b=new Uint8Array(16);' +
	'crypto.getRandomValues(b);b[6]=b[6]&15|64;b[8]=b[8]&63|128;var h=Array.from(b,function(x){return(x+256).toString(16).slice(1)}).join("");' +
	'return h.slice(0,8)+"-"+h.slice(8,12)+"-"+h.slice(12,16)+"-"+h.slice(16,20)+"-"+h.slice(20)}}</script>';

http.createServer((req, res) => {
	let rel;
	try {
		rel = decodeURIComponent(new URL(req.url, 'http://x').pathname);
	} catch {
		res.writeHead(400).end('bad request');
		return;
	}
	let file = path.join(root, rel);
	if (!file.startsWith(root)) {
		res.writeHead(403).end('forbidden');
		return;
	}
	if (fs.existsSync(file) && fs.statSync(file).isDirectory()) file = path.join(file, 'index.html');
	fs.readFile(file, (err, data) => {
		if (err) {
			res.writeHead(404, {'content-type': 'text/plain'}).end('not found');
			return;
		}
		const ext = path.extname(file).toLowerCase();
		if (ext === '.html') data = Buffer.from(data.toString('utf8').replace(/<head[^>]*>/i, m => m + POLYFILL), 'utf8');
		res.writeHead(200, {'content-type': TYPES[ext] || 'application/octet-stream', 'cache-control': 'no-cache'});
		res.end(data);
	});
}).listen(Number(portArg), bind, () => console.log(`serving ${root} on http://${bind}:${portArg}/`));
