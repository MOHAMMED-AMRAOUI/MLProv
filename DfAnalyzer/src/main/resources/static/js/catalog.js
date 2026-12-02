(async function loadCatalog() {
    const status = document.getElementById('catalog-status');
    const list = document.getElementById('flow-list');
    try {
        const response = await fetch('/api/dataflows/list');
        if (!response.ok) throw new Error('Catalog request failed');
        const flows = await response.json();
        for (const flow of flows) {
            const row = document.createElement('li');
            const link = document.createElement('a');
            link.href = '/dfview/visualization?dfId=' + encodeURIComponent(flow.id);
            const tag = document.createElement('strong');
            tag.textContent = flow.tag;
            const id = document.createElement('small');
            id.textContent = 'ID ' + flow.id;
            const arrow = document.createElement('span');
            arrow.className = 'row-arrow';
            arrow.setAttribute('aria-hidden', 'true');
            arrow.textContent = '→';
            link.append(tag, id, arrow);
            row.append(link);
            list.append(row);
        }
        document.getElementById('flow-count').textContent = String(flows.length);
        status.textContent = flows.length ? '' : 'No dataflows recorded. Run an instrumented pipeline to see its graph here.';
        status.hidden = flows.length > 0;
    } catch (error) {
        status.textContent = 'Could not load dataflows. Check the DfAnalyzer connection and reload the page.';
    }
})();
