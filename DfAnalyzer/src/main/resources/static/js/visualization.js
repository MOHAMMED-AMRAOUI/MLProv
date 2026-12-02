/**
 * DfAnalyzer visualization, originally developed by Thaylon Guedes.
 */
var network;
var app = new Vue({
    el: '#app',
    data: {
        attMap: {}, graph: { nodes: [], edges: [] }, selectedElemet: null,
        selectedId: '', query: dataset.$data, status: 'Loading graph…',
        canExpand: !!document.fullscreenEnabled, expanded: false
    },
    methods: {
        async loadGraph() {
            try {
                const id = new URLSearchParams(location.search).get('dfId');
                const response = await fetch('/api/dataflows/' + encodeURIComponent(id));
                if (!response.ok) throw new Error('Graph request failed');
                const result = await response.json();
                this.attMap = result.allAttrsMap;
                this.graph = result.graph;
                this.status = this.graph.nodes.length ? '' : 'This dataflow has no recorded datasets.';
                const options = {
                    interaction: { hover: true },
                    layout: { randomSeed: 17 },
                    physics: { barnesHut: { springLength: 155, avoidOverlap: 0.6 } },
                    nodes: { margin: 12, font: { face: 'Segoe UI', color: '#143941' },
                             color: { background: '#e1f3ee', border: '#448c80' } },
                    edges: { font: { size: 12, face: 'Segoe UI' } }
                };
                const colors = {
                    input: { background: '#e8eaf9', border: '#797cb2' },
                    output: { background: '#d8efe8', border: '#4c897a' }
                };
                const nodes = this.graph.nodes.map(node => Object.assign({}, node, {
                    color: Object.assign({ highlight: { background: '#115c55', border: '#073d38' } },
                        node.color ? colors.input : colors.output),
                    chosen: { label: (style, id, selected) => { if (selected) style.color = '#ffffff'; } }
                }));
                network = new vis.Network(document.getElementById('mynetwork'), { nodes, edges: this.graph.edges }, options);
                network.on('click', event => this.inspect(event.nodes[0]));
            } catch (error) {
                this.status = 'Could not load the dataset graph. Check the connection and reload the page.';
            }
        },
        inspect(id) {
            this.selectedElemet = this.attMap[id] || null;
            this.selectedId = this.selectedElemet ? id : '';
            this.query.CheckedAtt = this.selectedElemet
                ? (this.query.dataSetSelectedAtt[this.selectedElemet.name] || []).slice() : [];
            this.query.Conditions = '';
            $('#saved').hide();
        },
        selectFromMenu(value) {
            const node = this.graph.nodes.find(item => String(item.id) === value);
            if (network) {
                network.selectNodes(node ? [node.id] : []);
                if (node) network.focus(node.id, { scale: Math.max(1, network.getScale()) });
            }
            this.inspect(node && node.id);
        },
        fitGraph() { if (network) network.fit(); },
        zoom(factor) {
            if (network) network.moveTo({ scale: Math.max(0.1, Math.min(3, network.getScale() * factor)) });
        },
        toggleFullscreen() {
            if (document.fullscreenElement) document.exitFullscreen();
            else document.getElementById('graph-panel').requestFullscreen();
        },
        saveSelection() { dataset.save(); },
        runQuery() { dataset.run(); }
    },
    mounted() {
        document.addEventListener('fullscreenchange', () => {
            this.expanded = !!document.fullscreenElement;
            if (network) requestAnimationFrame(() => { network.redraw(); network.fit(); });
        });
        this.loadGraph();
    }
});
