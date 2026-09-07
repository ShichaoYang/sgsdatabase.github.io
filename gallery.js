"use strict";
const {servers, filterRows, matchingSources, imagesFor} = GalleryModel;
const $ = id => document.getElementById(id);
const esc = value => String(value ?? "").replace(/[&<>"']/g, ch => ({"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"}[ch]));
const safeUrl = value => { try { const u = new URL(value); return u.protocol === "https:" ? u.href : ""; } catch { return ""; } };
const PAGE_SIZE = 72;
const state = {q:"", server:"", quality:"", artist:"", sort:"newest", view:"grid", page:1};
let rows = [], generatedAt = "", visible = [], modalImages = [], imageIndex = 0, previousFocus;
const serverTags = row => row.serverCodes.map(code => `<span class="tag ${esc(code)}">${esc(servers[code])}</span>`).join("");
const dateLabel = row => row.sortTimestamp ? `${row.dateBasis === "release" ? "上线" : "收录"} ${row.sortTimestamp.slice(0,10)}` : "时间待补";

function acceptData(data) {
  if (data.schemaVersion !== 2 || !Array.isArray(data.skins)) throw new Error("请选择新版 skins.json 数据文件");
  rows = data.skins;
  generatedAt = data.generatedAt || "";
  fillSelect("serverFilter", Object.entries(servers).map(([value,label]) => ({value,label})), "全部服务器");
  const unique = field => [...new Set(rows.flatMap(row => row[field]))].filter(Boolean).sort((a,b) => a.localeCompare(b,"zh-CN"));
  fillSelect("qualityFilter", unique("qualities").map(value => ({value,label:value})), "全部品质");
  fillSelect("artistFilter", unique("artists").map(value => ({value,label:value})), "全部画师");
  $("loadError").hidden = true;
  state.page = 1;
  render();
}

function fillSelect(id, options, first) {
  $(id).innerHTML = `<option value="">${first}</option>` + options.map(o => `<option value="${esc(o.value)}">${esc(o.label)}</option>`).join("");
}

function renderCard(row) {
  const images = imagesFor(row, state);
  const image = images[0];
  const media = image ? `<button class="thumbBtn" data-open="${esc(row.id)}" aria-label="查看 ${esc(row.skinName)} ${esc(row.generalName)}"><img src="${esc(safeUrl(image.url))}" loading="lazy" decoding="async" alt="${esc(row.skinName)}">${images.length > 1 ? `<span class="imageCount">${images.length} 张</span>` : ""}</button>` : '<div class="noImage">静态图片待补</div>';
  return `<article class="card" data-id="${esc(row.id)}">${media}<div class="cardBody"><div class="skinName">${esc(row.skinName)}</div><div class="general" title="${esc(row.generalNames.join(" / "))}">${esc(row.generalNames.join(" / "))}</div><div class="meta">${serverTags(row)}${row.qualities.map(q=>`<span class="tag">${esc(q)}</span>`).join("")}</div>${row.artists.length ? `<div class="artist">${esc(row.artists.join(" / "))}</div>` : ""}<div class="cardFoot"><span>${esc(dateLabel(row))}</span><a href="${esc(safeUrl(row.sources[0].sourceUrl))}" target="_blank" rel="noreferrer">BWIKI 来源</a></div></div></article>`;
}

function renderTable(list) {
  return '<table><thead><tr><th>图片</th><th>皮肤</th><th>武将</th><th>服务器</th><th>品质</th><th>画师</th><th>时间</th></tr></thead><tbody>' + list.map(row => {
    const image = imagesFor(row, state)[0];
    return `<tr><td>${image ? `<button class="miniBtn" data-open="${esc(row.id)}" aria-label="查看 ${esc(row.skinName)}"><img src="${esc(safeUrl(image.url))}" alt="${esc(row.skinName)}" loading="lazy"></button>` : "待补"}</td><td>${esc(row.skinName)}</td><td>${esc(row.generalNames.join(" / "))}</td><td><div class="meta">${serverTags(row)}</div></td><td>${esc(row.qualities.join(" / "))}</td><td>${esc(row.artists.join(" / "))}</td><td>${esc(dateLabel(row))}</td></tr>`;
  }).join("") + '</tbody></table>';
}

function render() {
  visible = filterRows(rows, state);
  const pages = Math.max(1, Math.ceil(visible.length / PAGE_SIZE));
  state.page = Math.min(state.page, pages);
  const list = visible.slice((state.page-1)*PAGE_SIZE, state.page*PAGE_SIZE);
  $("stats").innerHTML = [[rows.length,"独立皮肤"],[rows.filter(r=>r.serverCodes.length>1).length,"跨服皮肤"],[new Set(rows.map(r=>r.generalName)).size,"武将"]].map(([n,label])=>`<div class="stat"><b>${n.toLocaleString()}</b><span>${label}</span></div>`).join("");
  $("subtitle").textContent = `十周年 · 移动版 · Online${generatedAt ? " · 更新于 " + generatedAt.slice(0,10) : ""}`;
  $("resultCount").textContent = `${visible.length.toLocaleString()} 款皮肤`;
  $("emptyView").hidden = visible.length > 0;
  $("gridView").hidden = state.view !== "grid";
  $("tableView").hidden = state.view !== "table";
  $("gridView").innerHTML = state.view === "grid" ? list.map(renderCard).join("") : "";
  $("tableView").innerHTML = state.view === "table" ? renderTable(list) : "";
  $("pageInfo").textContent = `${state.page} / ${pages}`;
  $("prevPage").disabled = state.page <= 1;
  $("nextPage").disabled = state.page >= pages;
  $("gridBtn").setAttribute("aria-pressed", state.view === "grid");
  $("tableBtn").setAttribute("aria-pressed", state.view === "table");
}

function showImage(index) {
  if (!modalImages.length) return;
  imageIndex = (index + modalImages.length) % modalImages.length;
  const image = modalImages[imageIndex];
  $("imageError").hidden = true;
  $("lightboxImage").hidden = false;
  $("lightboxImage").src = safeUrl(image.url);
  $("lightboxImage").alt = image.fileName;
  $("imageInfo").textContent = `${imageIndex+1} / ${modalImages.length} · ${image.width} × ${image.height} · ${image.serverCodes.map(code=>servers[code]).join(" / ")}`;
  $("prevImage").disabled = $("nextImage").disabled = modalImages.length < 2;
  $("imageList").querySelectorAll("button").forEach((button,i)=>button.setAttribute("aria-pressed",i===imageIndex));
}

function openLightbox(id) {
  const row = rows.find(row=>row.id===id);
  if (!row) return;
  modalImages = imagesFor(row,state);
  if (!modalImages.length) return;
  previousFocus = document.activeElement;
  $("lightboxTitle").textContent = row.skinName;
  $("lightboxGeneral").textContent = row.generalNames.join(" / ");
  $("lightboxServers").innerHTML = serverTags(row);
  $("imageList").innerHTML = modalImages.map((image,i)=>`<button data-image-index="${i}" aria-label="图片 ${i+1} ${esc(image.fileName)}" title="${esc(image.fileName)}"><img src="${esc(safeUrl(image.url))}" loading="lazy" alt="${esc(image.fileName)}"></button>`).join("");
  $("sourceList").innerHTML = row.sources.map(source=>`<div class="source"><a href="${esc(safeUrl(source.sourceUrl))}" target="_blank" rel="noreferrer">${esc(servers[source.serverCode])} · ${esc(source.generalName)}</a><p>${esc(source.quality)}${source.artist ? " · " + esc(source.artist) : ""}</p><p>${source.releaseDate ? "上线 " + esc(source.releaseDate.slice(0,10)) : "上线时间待补"}${source.discovery === "file-index" ? " · 文件库资源" : ""}</p></div>`).join("");
  showImage(0);
  $("lightbox").showModal();
  $("closeLightbox").focus();
}

function reset() {
  Object.assign(state,{q:"",server:"",quality:"",artist:"",sort:"newest",page:1});
  ["searchInput","serverFilter","qualityFilter","artistFilter"].forEach(id=>$(id).value="");
  $("sortSelect").value="newest";
  render();
}

let debounce;
$("searchInput").addEventListener("input",event=>{clearTimeout(debounce);debounce=setTimeout(()=>{state.q=event.target.value;state.page=1;render();},120);});
for (const [id,key] of [["serverFilter","server"],["qualityFilter","quality"],["artistFilter","artist"],["sortSelect","sort"]]) {
  $(id).addEventListener("change",event=>{state[key]=event.target.value;state.page=1;render();});
}
for (const [id,view] of [["gridBtn","grid"],["tableBtn","table"]]) $(id).addEventListener("click",()=>{state.view=view;render();});
for (const [id,direction] of [["prevPage",-1],["nextPage",1]]) $(id).addEventListener("click",()=>{state.page+=direction;render();window.scrollTo({top:0,behavior:"instant"});});
$("resetFilters").addEventListener("click",reset);
document.addEventListener("click",event=>{const target=event.target.closest("[data-open]");if(target)openLightbox(target.dataset.open);const image=event.target.closest("[data-image-index]");if(image)showImage(Number(image.dataset.imageIndex));});
$("closeLightbox").addEventListener("click",()=>$("lightbox").close());
$("lightbox").addEventListener("click",event=>{if(event.target===$("lightbox"))$("lightbox").close();});
$("lightbox").addEventListener("close",()=>{$("lightboxImage").removeAttribute("src");modalImages=[];previousFocus?.focus();});
$("lightbox").addEventListener("keydown",event=>{if(event.key==="ArrowLeft")showImage(imageIndex-1);if(event.key==="ArrowRight")showImage(imageIndex+1);});
$("prevImage").addEventListener("click",()=>showImage(imageIndex-1));
$("nextImage").addEventListener("click",()=>showImage(imageIndex+1));
$("lightboxImage").addEventListener("error",()=>{$("lightboxImage").hidden=true;$("imageError").hidden=false;});
document.addEventListener("error",event=>{if(event.target.matches?.(".thumbBtn img,.miniBtn img")){event.target.hidden=true;const label=document.createElement("span");label.textContent="图片暂时无法加载";event.target.parentElement.append(label);}},true);
$("chooseData").addEventListener("click",()=>$("dataFile").click());
$("dataFile").addEventListener("change",async event=>{try {acceptData(JSON.parse(await event.target.files[0].text()));reset();}catch(error){$("errorMessage").textContent=error.message;}});
(async()=>{
  try {
    const embedded=$("embeddedData");
    if(embedded){acceptData(JSON.parse(embedded.textContent));return;}
    const response=await fetch("skins.json",{cache:"no-cache"});
    if(!response.ok)throw new Error(`数据读取失败（${response.status}）`);
    acceptData(await response.json());
  } catch(error) {
    $("subtitle").textContent="数据未加载";
    $("loadError").hidden=false;
    $("errorMessage").textContent=location.protocol==="file:" ? "本地打开请选取 skins.json，或打开独立版网页。" : error.message;
  }
})();
