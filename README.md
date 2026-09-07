# 三服皮肤合集

## 更新

Python 3.10+，Node.js 仅用于前端测试。

```powershell
python -m pip install -r skin_gallery/requirements.txt
python skin_gallery/refresh.py
```

默认每次新建快照，并重新读取三个 BWIKI 的公开索引和页面。图片只保存原图 URL、尺寸和 SHA-1，不下载到本地。三个站共用请求限速；暂时性错误会退避重试，抓取未完成时不会替换网页数据。

输出位于 `outputs/skin_live_crawl/v2/`。部署时复制 `index.html`、`skin_gallery.html`、`skins_gallery.html`、`gallery.css`、`gallery-model.js`、`gallery.js`、`skins.json` 到 GitHub Pages 根目录。直接双击使用 `skin_gallery_standalone.html`。

同一次完整抓取可以离线重建：

```powershell
python skin_gallery/refresh.py --rebuild outputs/skin_live_crawl/snapshots/本次快照目录
```

## 数据入口

- 全部主空间页面、模板和分类索引，检查分类外的皮肤页。
- `Category:皮肤`、`Category:武将`、`Category:高清皮肤资源`。
- `embeddedin` 反查 `皮肤`、`初始皮肤`、`武将`、`界武将` 模板。
- Semantic MediaWiki 的皮肤分类、所属武将属性和武将分类查询。
- `revisions` 结构化解析模板参数，完整处理 `images`、`categories` 的 API continuation。
- `allimages` 全文件索引补足经典形象、国战、界限突破、使命成功/失败、巅峰及未建详情页的图片。通过实际文件信息确认原图 URL，不拼造 CDN 哈希地址。

## 合并与排序

同一标准武将名与皮肤名合并为一条记录，保留所有服务器来源、原始武将名、画师、品质和图片。神、魔武将不与普通武将合并。版本前缀仅在去掉后能匹配已知武将时移除；经典形象的国战、界限和不同形态保留各自条目。

跨服同名但图片不同会保留全部图片，可在放大窗切换。完全相同的图片按 SHA-1 合并，保留多个服务器来源。筛选项要求在同一来源记录上同时成立，避免“十周年 + 移动版画师”串服误匹配。

排序优先使用皮肤首次已知上线日期；缺失时采用图片首次已知上传时间，并在界面明确标为“收录”。这不是游戏实际发布时间的保证。不会把分类加入时间或最近编辑时间冒充上线日期。

`coverage_report.json` 记录每个入口的数量、未归属图片和无静态图片的条目。`source_records.json` 保留合并前的来源数据。只在文件库出现的图片会标记为 `file-index`，未知画师、品质、日期不猜测。

## 验证

```powershell
python -m unittest discover -s skin_gallery -p 'test_*.py'
node skin_gallery/test_gallery.cjs
```

程序拆分为 API 访问、索引审计、页面采集、数据标准化、网页构建五部分；网页的筛选逻辑可独立测试。旧的试验脚本和旧 JSON 不作为新抓取的缓存来源。
