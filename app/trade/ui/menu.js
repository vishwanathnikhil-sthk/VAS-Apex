/* The sidebar of Apex: twelve modules in five groups, from the one list in apex/menu.py. Loaded last, so it replaces what the earlier layers put in the menu.
   A group without a name shows its pages straight under the module, so most modules are two steps deep. */
const AXMENU = JSON.parse(document.getElementById('apexMenu').textContent || '{"groups":[],"modules":[],"daily":{}}');
const AXMENU_ICON = { tasks: 'tasks', sales: 'sales', pricing: 'pricing', projects: 'projects', purchase: 'purchase', subcon: 'subcon', billing: 'billing', accounts: 'accounts', insights: 'insights', master: 'catalogue', office: 'office', settings: 'settings' };
Object.assign(VI, {
  tasks: { o: '<rect class="o" x="4" y="4" width="16" height="16" rx="3"/><path class="o" d="M8 12.5l2.7 2.7L16.5 9.4"/>', f: '<rect class="f" x="4" y="4" width="16" height="16" rx="3"/>', d: '<path class="d" d="M8 12.5l2.7 2.7L16.5 9.4"/>' },
  pricing: { o: '<path class="o" d="M4 17.5L15.5 6a2.1 2.1 0 0 1 3 3L7 20.5H4zM13.5 8l3 3"/>', f: '<path class="f" d="M4 17.5L15.5 6a2.1 2.1 0 0 1 3 3L7 20.5H4z"/>', d: '<path class="d" d="M13.5 8l3 3"/>' },
  subcon: { o: '<path class="o" d="M4 17h16M6 17v-2.5a6 6 0 0 1 12 0V17M10 8.8V6h4v2.8"/>', f: '<path class="f" d="M6 17v-2.5a6 6 0 0 1 12 0V17z"/>', d: '<path class="d" d="M10 8.8V12M14 8.8V12"/>' },
});
(() => {
  for (const [, , groups] of AXMENU.modules) for (const [, pages] of groups) for (const [name, tab, words] of pages) {
    const old = (PAGE_NAMES[tab] || ['', ''])[1];
    PAGE_NAMES[tab] = [name, [words, old, (PAGE_NAMES[tab] || [''])[0]].filter(Boolean).join(' | ')];
  }
  NAV3.splice(0, NAV3.length, ...AXMENU.modules.map(([k, name, groups]) => ({ g: k, name, icon: AXMENU_ICON[k], cats: groups.map(([g, pages]) => ({ c: g || name, d: '', pages: pages.map(([n, t]) => [n, t]) })) })));
  Object.keys(V5_TREE).forEach(k => delete V5_TREE[k]);
  AXMENU.modules.forEach(([k, , groups]) => { V5_TREE[k] = groups.map(([g, pages]) => [g, '', pages.map(p => p[1])]); });
  Object.keys(V5_DAILY).forEach(k => delete V5_DAILY[k]);
  for (const [role, tabs] of Object.entries(AXMENU.daily)) {
    const day = new Set(tabs);
    AXMENU.modules.forEach(([k, , groups]) => { if (groups.some(([, pages]) => pages.some(p => day.has(p[1])))) day.add('apex:/overview/' + k); });
    V5_DAILY[role] = [...day];
  }
  document.querySelectorAll('.settabs [data-st]').forEach(b => { const n = PAGE_NAMES['settings:' + b.dataset.st]; if (n) b.textContent = n[0]; });
})();
/* the group heading over the first module of each group that this person sees */
function menuGroup(key, before) { const g = AXMENU.groups.find(x => x[1].includes(key)); return g && !g[1].includes(before) ? `<div class="v5sec">${esc(g[0])}</div>` : ''; }
