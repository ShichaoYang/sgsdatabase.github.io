(function (root) {
  "use strict";
  const servers = {sgs: "十周年", msgs: "移动版", sgsol: "Online"};
  const qualityRank = {"至尊": 12, "典藏": 11, "限定": 10, "传说": 9, "史诗": 8, "稀有": 7, "精良": 6, "普通": 5, "绝版": 4, "原画": 2, "默认": 1, "未知": 0};
  const compareText = (a, b) => String(a || "").localeCompare(String(b || ""), "zh-Hans-CN");

  function matchingSources(row, state) {
    return row.sources.filter(source => (!state.server || source.serverCode === state.server)
      && (!state.quality || source.quality === state.quality)
      && (!state.artist || source.artist === state.artist));
  }

  function filterRows(rows, state) {
    const q = (state.q || "").normalize("NFKC").trim().toLocaleLowerCase();
    const list = rows.filter(row => matchingSources(row, state).length && (!q ||
      [row.skinName, row.generalName, ...row.generalNames, ...row.artists].some(value =>
        String(value).normalize("NFKC").toLocaleLowerCase().includes(q))));
    return list.sort((a, b) => {
      const newest = compareText(b.sortTimestamp, a.sortTimestamp) || compareText(a.generalName, b.generalName);
      if (state.sort === "quality") return (qualityRank[b.qualities[0]] || 0) - (qualityRank[a.qualities[0]] || 0) || newest;
      if (state.sort === "general") return compareText(a.generalName, b.generalName) || newest;
      if (state.sort === "skin") return compareText(a.skinName, b.skinName) || newest;
      if (state.sort === "artist") return compareText(a.artists[0], b.artists[0]) || newest;
      return newest;
    });
  }

  function imagesFor(row, state) {
    const sources = matchingSources(row, state);
    const codes = new Set(sources.map(s => s.serverCode));
    const keys = new Set(sources.map(s => s.serverCode + ":" + s.pageName));
    return row.images.filter(image => image.sourceKeys
      ? image.sourceKeys.some(key => keys.has(key))
      : image.serverCodes.some(code => codes.has(code)));
  }

  const api = {servers, filterRows, matchingSources, imagesFor};
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.GalleryModel = api;
})(typeof window !== "undefined" ? window : globalThis);
