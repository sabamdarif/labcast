// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Run Alpine Linux and its pseudoterminal away from the page thread.

import { createKernel, webCpuBlocker, wispBackend } from "../../vendor/terminal/unkernel/web.mjs";

let shell;
let size;
const MAX_PENDING_OUTPUT = 64 * 1024;
let painting = false;
let pending = [];
let pendingBytes = 0;
let resumeOutput;

function sendOutput(bytes) {
  painting = true;
  postMessage({type: "output", bytes});
}

// Collect chunks while xterm paints the previous write.
function finishPaint() {
  painting = false;
  if (pending.length) {
    const bytes = new Uint8Array(pendingBytes);
    let offset = 0;
    for (const chunk of pending) {
      bytes.set(chunk, offset);
      offset += chunk.byteLength;
    }
    pending = [];
    pendingBytes = 0;
    sendOutput(bytes);
  }
  resumeOutput?.();
  resumeOutput = undefined;
}

// The read-only distro has an in-memory writable layer for this session.
async function boot(networkPath) {
  const cpus = navigator.hardwareConcurrency >= 4 && !webCpuBlocker() ? 2 : 1;
  let net;
  if (networkPath) {
    const url = new URL(networkPath, self.location.origin);
    url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
    net = wispBackend(url.href);
  }
  const vm = await createKernel({
    distro: new URL("../../vendor/terminal/unkernel/alpine.erofs", import.meta.url),
    memoryMiB: 128,
    cpus,
    net,
  });
  shell = await vm.spawn(undefined, undefined, size);
  shell.resize(size.cols, size.rows);
  postMessage({type: "ready"});

  await shell.output.pipeTo(new WritableStream({
    write(bytes) {
      if (!bytes.byteLength) return;
      if (!painting) {
        sendOutput(bytes);
        return;
      }
      pending.push(bytes);
      pendingBytes += bytes.byteLength;
      if (pendingBytes >= MAX_PENDING_OUTPUT) {
        return new Promise((resolve) => { resumeOutput = resolve; });
      }
    },
    async close() {
      while (painting) {
        await new Promise((resolve) => { resumeOutput = resolve; });
      }
    },
  }));
  await shell.ended;
  postMessage({type: "exit"});
}

function reportError(error) {
  postMessage({type: "error", message: error.message});
}

onmessage = ({data}) => {
  if (data.type === "start") {
    size = data.size;
    boot(data.networkPath).catch(reportError);
  } else if (data.type === "resize") {
    size = data.size;
    shell?.resize(size.cols, size.rows);
  } else if (data.type === "redraw" && shell) {
    shell.resize(size.cols + 1, size.rows);
    shell.resize(size.cols, size.rows);
  } else if (data.type === "input") {
    shell?.write(data.value).catch(reportError);
  } else if (data.type === "painted") {
    finishPaint();
  }
};
