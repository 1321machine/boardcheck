// 在编辑器内取 DRC 与画布事实，供 scripts/verify_with_cli.py 与文件侧解析结果对照。
const out = { ok: true, boards: [], drcErrors: [] };

const proj = await eda.dmt_Project.getCurrentProjectInfo();
out.projectId = proj && proj.uuid;
out.projectName = proj && proj.name;

let boards = [];
for (let i = 0; i < 30; i++) {
	try {
		await eda.dmt_Project.waitForReady();
		boards = (await eda.dmt_Board.getAllBoardsInfo()) || [];
	} catch (e) { boards = []; }
	if (boards.length) break;
	await new Promise((r) => setTimeout(r, 500));
}

function parseDrcEntry(boardName, e) {
	const row = { board: boardName, type: e.type || e.level || 'unknown', rule: e.rule || null, message: '' };
	let payload = e.message;
	if (typeof payload === 'string') {
		try {
			const j = JSON.parse(payload);
			row.rule = row.rule || j.rule || null;
			row.message = j.rule || payload;
			row.primitives = j.primitives || [];
		} catch (err) {
			row.message = payload;
		}
	} else {
		row.message = e.message || e.title || '';
	}
	return row;
}

for (const board of boards) {
	const entry = { board: board.name };
	try {
		const schInfo = await eda.dmt_Schematic.getSchematicInfo(board.schematic.uuid);
		entry.schematic = schInfo.name;
		const page = (schInfo.page || [])[0];
		entry.page = page && page.name;
		const tabId = await eda.dmt_EditorControl.openDocument(page.uuid);
		if (tabId) await eda.dmt_EditorControl.waitForDocumentReady(tabId);
		try { await eda.sch_Document.waitForAllDocsConsistent(); } catch (e) { entry.consistencyError = String(e); }

		const comps = await eda.sch_PrimitiveComponent.getAll();
		entry.components = (comps || []).filter((c) => {
			try { return c.getState_ComponentType() === 'part'; } catch (e) { return true; }
		}).length;

		let errs = [];
		try {
			const r = await eda.sch_Drc.check(true, false, true);
			if (Array.isArray(r)) errs = r;
			else if (r && Array.isArray(r.value)) errs = r.value;
			else entry.drcBool = r;
		} catch (e) { entry.drcError = String(e && e.message ? e.message : e); }
		entry.drcCount = errs.length;
		for (const e of errs) out.drcErrors.push(parseDrcEntry(board.name, e));
	} catch (e) { entry.error = String(e && e.message ? e.message : e); }
	out.boards.push(entry);
}
return out;