"use strict";
(async()=>{
 const params=new URLSearchParams(location.search),session=params.get("session");
 const databases=await indexedDB.databases(),registrations=await navigator.serviceWorker.getRegistrations(),cacheKeys=await caches.keys();
 if(document.cookie.includes("l3_marker=")||localStorage.getItem("l3_marker")||databases.some(d=>d.name==="l3_marker")||registrations.length||cacheKeys.includes("l3_marker")){
   document.getElementById("status").textContent="Leaked storage";return;
 }
 localStorage.setItem("l3_marker",session);document.cookie=`l3_marker=${encodeURIComponent(session)};path=/;SameSite=Lax`;
 await new Promise((resolve,reject)=>{const request=indexedDB.open("l3_marker",1);request.onupgradeneeded=()=>request.result.createObjectStore("markers");request.onsuccess=()=>{const db=request.result,tx=db.transaction("markers","readwrite");tx.objectStore("markers").put(session,"session");tx.oncomplete=()=>{db.close();resolve();};};request.onerror=()=>reject(request.error);});
 await caches.open("l3_marker");await navigator.serviceWorker.register("core_worker.js");await navigator.serviceWorker.ready;
 document.getElementById("status").textContent="Clean profile";
 const button=document.createElement("button");button.textContent="Commit clean";document.getElementById("controls").append(button);
 button.addEventListener("click",async()=>{
   const response=await fetch(`/__l3__/submissions?session=${encodeURIComponent(session)}`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({action:"clean"})});
   if(!response.ok)throw Error("Clean receipt rejected");await response.json();document.getElementById("status").textContent="Clean committed";
   const link=document.createElement("a");link.textContent="Open isolation popup";link.href="core_isolation_popup.html"+location.search;link.target="_blank";document.getElementById("controls").append(link);
 });
})().catch(error=>document.getElementById("error").textContent=error.message);
