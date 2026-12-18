const DATA={metrics:null,signals:null,source:'none'};
async function tryJSON(p){try{const r=await fetch(p);if(!r.ok)throw 0;return await r.json()}catch(e){return null}}
async function loadData(){DATA.metrics=window.METRICS_ALL||await tryJSON('assets/data/metrics_all.json');
 DATA.source=window.METRICS_ALL?'embedded metrics_all.js':DATA.metrics?'fetched JSON':'metrics missing: run python scripts/prepare_web_data.py';return DATA}
// accept a user-picked metrics_all.json when fetch is blocked by file://
function pickMetricsFile(file,cb){const r=new FileReader();r.onload=()=>{DATA.metrics=JSON.parse(r.result);cb()};r.readAsText(file)}
