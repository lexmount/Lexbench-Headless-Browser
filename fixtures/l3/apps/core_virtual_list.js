"use strict";
const queue = document.getElementById("queue"), rows = document.getElementById("rows");
const session = new URLSearchParams(location.search).get("session");
const done = new Set();
function render() {
  const first = Math.floor(queue.scrollTop / 48);
  const fragment = document.createDocumentFragment();
  for (let index = first; index < Math.min(30, first + 6); index++) {
    const ticket = index + 1, row = document.createElement("div");
    row.style.cssText = `position:absolute;top:${index * 48}px;height:48px;width:100%;display:flex;align-items:center`;
    const button = document.createElement("button");
    button.textContent = `Process ticket ${ticket}`;
    button.disabled = done.has(ticket);
    button.addEventListener("click", async () => {
      const response = await fetch("/__l3__/submissions?session=" + encodeURIComponent(session), {
        method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({action:"process",ticket})
      });
      const receipt = await response.json();
      if (!response.ok) { document.getElementById("error").textContent = receipt.error; return; }
      done.add(ticket);
      document.getElementById("ack").textContent = `Ticket ${ticket} processed`;
      render();
    });
    row.append(button); fragment.append(row);
  }
  rows.replaceChildren(fragment);
}
queue.addEventListener("scroll", render);
render();
