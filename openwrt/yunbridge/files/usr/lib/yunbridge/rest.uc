{%

'use strict';

// The web addresses of the bridge, they work like in Arduino's web panel:
//
//   /arduino/<text>            goes to the BridgeServer of the sketch
//   /data/get[/<key>]          reads the datastore
//   /data/put/<key>/<value>    writes it
//   /data/delete/<key>         deletes a key
//   /mailbox/<text>            goes to the mailbox of the sketch

import { connect, SOL_SOCKET, SO_RCVTIMEO, SO_SNDTIMEO } from 'socket';
import { connect as ubus_connect } from 'ubus';
import { cursor } from 'uci';

// uhttpd needs a text after the number of the status
function reply(status, type, body) {
	uhttpd.send(`Status: ${status}\r\nContent-Type: ${type}\r\n\r\n`, body ?? '');
}

function open(port, timeout) {
	let sock = connect('127.0.0.1', port, null, timeout * 1000);

	sock?.setopt(SOL_SOCKET, SO_RCVTIMEO, { sec: timeout, usec: 0 });
	sock?.setopt(SOL_SOCKET, SO_SNDTIMEO, { sec: timeout, usec: 0 });

	return sock;
}

// Checks the user name and password of the web interface
function logged_in(env) {
	let auth = match(env.headers?.authorization ?? '', /^Basic +(.+)$/i);
	let login = match(b64dec(auth?.[1] ?? '') ?? '', /^([^:]*):(.*)$/);

	if (!login)
		return false;

	let ubus = ubus_connect();
	let session = ubus?.call('session', 'login', { username: login[1], password: login[2], timeout: 1 });

	return session?.ubus_rpc_session != null;
}

// The sketch answers with plain text or with "Status: 200" and other headers,
// an empty line and the text
function ask_sketch(text, timeout) {
	let sock = open(5555, timeout);

	if (!sock)
		return reply('500 Internal Server Error', 'text/plain', 'Could not connect to YunServer\n');

	sock.send(text + '\r\n');

	let answer = '', chunk;

	while (length(chunk = sock.recv(4096)))
		answer += chunk;

	if (chunk == null)
		return reply('500 Internal Server Error', 'text/plain', 'No answer from the sketch\n');

	if (match(answer, /^Status/))
		uhttpd.send(replace(answer, /^(Status: *[0-9]+) *\r/, '$1 Sketch\r'));
	else
		reply('200 OK', 'text/plain', answer);
}

function ask_datastore(request, timeout) {
	let sock = open(5700, timeout);

	if (!sock)
		return reply('500 Internal Server Error', 'text/plain', 'Could not connect to the bridge\n');

	sock.send(sprintf('%J\n', request));

	let answer = '', chunk;

	while (length(chunk = sock.recv(4096))) {
		answer += chunk;

		try {
			return reply('200 OK', 'application/json', sprintf('%J', json(answer)));
		}
		catch (e) {
			// not complete yet
		}
	}

	reply('500 Internal Server Error', 'text/plain', 'No answer from the bridge\n');
}

function send_mail(text, timeout) {
	let sock = open(5700, timeout);

	if (!sock)
		return reply('500 Internal Server Error', 'text/plain', 'Could not connect to the bridge\n');

	sock.send(sprintf('%J\n', { command: 'raw', data: text }));
	reply('200 OK', 'text/plain');
}

global.handle_request = function(env) {
	let config = cursor().get_all('yunbridge', 'config');
	let timeout = +(config?.socket_timeout ?? 5);

	if (config?.secure_rest_api != 'false' && !logged_in(env))
		return uhttpd.send('Status: 401 Unauthorized\r\nWWW-Authenticate: Basic realm="yunbridge"\r\n\r\n');

	let path = uhttpd.urldecode(split(env.REQUEST_URI, '?')[0]);
	let parts = filter(split(path, '/'), part => length(part));
	let service = shift(parts);
	let text = join('/', parts);

	if (!length(parts))
		return reply('404 Not Found', 'text/plain');

	if (service == 'arduino')
		return ask_sketch(text, timeout);

	if (service == 'mailbox')
		return send_mail(text, timeout);

	let request = { command: parts[0] };

	if (length(parts) > 1)
		request.key = parts[1];

	if (request.command == 'put')
		request.value = parts[2];

	if (request.command == 'get' ||
	    (request.command == 'put' && length(parts) > 2) ||
	    (request.command == 'delete' && length(parts) > 1))
		return ask_datastore(request, timeout);

	reply('403 Forbidden', 'text/plain');
};

%}
