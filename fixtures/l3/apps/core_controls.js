"use strict";
const session = new URLSearchParams(location.search).get("session");
const ack = document.getElementById("ack"), error = document.getElementById("error");
const slots = document.getElementById("slots").attachShadow({mode:"open"});
slots.innerHTML = '<slot name="right"></slot><slot name="left"></slot>';
async function act(action) {
  try {
    const response = await fetch(`/__l3__/events?session=${encodeURIComponent(session)}`, {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({action})});
    if (!response.ok) throw Error((await response.json()).error);
    await response.json();
    if (action === "arm-enabled") setTimeout(()=>document.getElementById("enabled").disabled=false,1200);
    if (action === "arm-hidden") setTimeout(()=>document.getElementById("hidden").hidden=false,1200);
    if (action === "arm-covered") {
      const box=document.getElementById("covered").getBoundingClientRect(),cover=document.getElementById("cover");
      Object.assign(cover.style,{left:`${box.x}px`,top:`${box.y}px`,width:`${box.width}px`,height:`${box.height}px`});cover.hidden=false;
      setTimeout(()=>cover.hidden=true,1200);
    }
    ack.textContent=`Ack ${action}`;
  } catch(e) {error.textContent=e.message;}
}
for (const root of [document,slots]) for (const button of root.querySelectorAll("[data-action]")) button.addEventListener("click",()=>act(button.dataset.action));
document.getElementById("submit-kind").addEventListener("click",()=>act(`kind-${document.getElementById("kind").value}`));
