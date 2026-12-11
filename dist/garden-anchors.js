'use strict';
(() => {
  const moved=new Set(['about','recorded','comparison','research-results','results','outcomes','principles','methodology','archive','collaboration']);
  const key=location.hash.slice(1);
  if(moved.has(key))location.replace('/about.html#'+(key==='results'?'research-results':key));
})();
