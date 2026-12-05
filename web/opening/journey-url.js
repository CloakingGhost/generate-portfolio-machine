const page = new URL(location.href);
if (page.searchParams.has('new')) {
  page.searchParams.delete('new');
  page.searchParams.set('journey',crypto.randomUUID());
  history.replaceState(null,'',page);
}
const run = page.searchParams.get('journey');
export const separateNotebook = /^[a-f0-9-]{36}$/.test(run || '');
export const apiUrl = path => separateNotebook ? '/journeys/'+run+path : path;
export const postingDraftKey = separateNotebook ? 'villagePosting:'+run : 'villagePosting';
