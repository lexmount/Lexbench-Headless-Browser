"use strict";

// The MCP adapter schedules a forced exit during cleanup. A large oracle
// result must reach the pipe before that timer can start, even under load.
function emitL3Result(value, stream = process.stdout) {
  return new Promise((resolve, reject) => {
    stream.write(JSON.stringify(value), error => error ? reject(error) : resolve());
  });
}

module.exports = { emitL3Result };
