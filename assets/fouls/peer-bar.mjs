// The scale always includes zero. Signed values fill to the left of zero.
export function peerBar(value, benchmark, max, benchmarkLabel, min = 0) {
  const position = number => 100*(number-min)/(max-min);
  const end = Number.isFinite(value) ? position(value) : position(0);
  const start = position(0);
  const zero = min<0 ? '<span class="peer-bar-zero" style="left:'+start+'%"></span>' : '';
  const tick = Number.isFinite(benchmark)
    ? '<span class="benchmark-marker" style="left:'+position(benchmark)+'%"></span>' : '';
  return '<div class="peer-bar" aria-hidden="true"'+(tick?' title="'+benchmarkLabel+'"':'')+'>'+
    '<div class="peer-bar-fill" style="left:'+Math.min(start,end)+'%;width:'+Math.abs(end-start)+'%"></div>'+
    zero+tick+'</div>'+(tick?'<span class="mix-sr-only">'+benchmarkLabel+'</span>':'');
}
