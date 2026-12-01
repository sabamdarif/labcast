// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Run Alpine Linux and its pseudoterminal away from the page thread.

import { createKernel } from "../../vendor/terminal/unkernel/web.mjs";

let shell;
let size;
let acknowledge;

// The read-only distro has an in-memory writable layer for this session.
async function boot() {
  const vm = await createKernel({
    distro: new URL("../../vendor/terminal/unkernel/alpine.erofs", import.meta.url),
    memoryMiB: 128,
  });
  shell = await vm.spawn(undefined, undefined, size);
  shell.resize(size.cols, size.rows);
  postMessage({type: "ready"});

  // Wait for the renderer before reading more from the PTY.
  await shell.output.pipeTo(new WritableStream({
    write(bytes) {
      return new Promise((resolve) => {
        acknowledge = resolve;
        postMessage({type: "output", bytes});
      });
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
    boot().catch(reportError);
  } else if (data.type === "resize") {
    size = data.size;
    shell?.resize(size.cols, size.rows);
  } else if (data.type === "redraw" && shell) {
    shell.resize(size.cols + 1, size.rows);
    shell.resize(size.cols, size.rows);
  } else if (data.type === "input") {
    shell?.write(data.value).catch(reportError);
  } else if (data.type === "painted") {
    acknowledge?.();
    acknowledge = null;
  }
};
