// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Forward authenticated terminal streams to public web addresses.

import {lookup} from "node:dns/promises";
import {createServer} from "node:http";
import {logging, packet, server} from "@mercuryworkshop/wisp-js/server";
import ipaddr from "ipaddr.js";
import {WebSocketServer} from "ws";

const MAX_CLIENTS = 256;
const MAX_STUDENT_CLIENTS = 4;
const MAX_STREAMS = 16;
const SEND_BUFFER_BYTES = 256 * 1024;
const clients = new Map();
const {LABCAST_WISP_SOCKET, LABCAST_WISP_BIND, LABCAST_WISP_PORT} = process.env;

if (!LABCAST_WISP_SOCKET && (!LABCAST_WISP_BIND || !LABCAST_WISP_PORT)) {
  throw new Error("Set LABCAST_WISP_SOCKET or both LABCAST_WISP_BIND and LABCAST_WISP_PORT.");
}

const ports = [80, 443];
const ipv6Global = ipaddr.parse("2000::");
const publicName = /^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]*\.?$/i;

Object.assign(server.options, {
  allow_direct_ip: false,
  allow_udp_streams: false,
  port_whitelist: ports,
  send_buffer_size: 16,
  async dns_method(hostname) {
    const addresses = await lookup(hostname, {all: true, order: "ipv4first"});
    const result = addresses.find(({address}) => {
      const ip = ipaddr.process(address);
      return ip.range() === "unicast" &&
        (ip.kind() === "ipv4" || ip.match(ipv6Global, 3));
    });
    if (!result) throw new Error("Destination has no public address.");
    return result.address;
  },
});

class WebConnection extends server.ServerConnection {
  create_stream(id, type, hostname, port) {
    if (type !== packet.stream_types.TCP || !ports.includes(port) ||
        hostname.length > 253 || !publicName.test(hostname)) {
      return this.send_close_packet(id, packet.close_reasons.HostBlocked);
    }
    if (Object.keys(this.streams).length >= MAX_STREAMS) {
      return this.send_close_packet(id, packet.close_reasons.ConnThrottled);
    }
    super.create_stream(id, type, hostname, port);
  }
}

logging.set_level(logging.ERROR);
const websocket = new WebSocketServer({noServer: true, maxPayload: 64 * 1024});
const http = createServer((request, response) => {
  response.writeHead(request.url === "/ready/" ? 204 : 404).end();
});

http.on("upgrade", (request, socket, head) => {
  const student = request.headers["x-labcast-student"];
  if (request.url?.split("?", 1)[0] !== "/wisp/" || !/^\d+$/.test(student ?? "")) {
    socket.end("HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n");
    return;
  }
  if (websocket.clients.size >= MAX_CLIENTS || (clients.get(student) ?? 0) >= MAX_STUDENT_CLIENTS) {
    socket.end("HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\n\r\n");
    return;
  }

  websocket.handleUpgrade(request, socket, head, async (ws) => {
    clients.set(student, (clients.get(student) ?? 0) + 1);
    ws.once("close", () => {
      const remaining = clients.get(student) - 1;
      if (remaining) clients.set(student, remaining);
      else clients.delete(student);
    });
    const connection = new WebConnection(ws, "/wisp/", {wisp_version: 1});
    connection.ws.send_buffer_size = SEND_BUFFER_BYTES;
    try {
      await connection.setup();
      await connection.run();
    } catch {
      await connection.cleanup();
    }
  });
});

if (LABCAST_WISP_SOCKET) {
  process.umask(0o077);
  http.listen(LABCAST_WISP_SOCKET);
} else {
  http.listen(Number(LABCAST_WISP_PORT), LABCAST_WISP_BIND);
}

process.on("SIGTERM", () => {
  for (const ws of websocket.clients) ws.terminate();
  http.close();
});
