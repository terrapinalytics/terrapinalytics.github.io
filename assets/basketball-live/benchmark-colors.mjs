export function rateColorSignal([events,opportunities],[seasonEvents,seasonOpportunities]) {
  const benchmark = seasonEvents/seasonOpportunities;
  // The minimum span keeps a tiny season rate from turning a small absolute change into a full tint.
  const difference = (events/opportunities-benchmark)/Math.max(.15,benchmark/2);
  // Either observed or expected events can support a color, such as zero turnovers when many were expected.
  const eventCount = Math.max(events,opportunities*benchmark);
  const sampleSize = Math.min(opportunities,seasonOpportunities);
  const confidence = Math.min(sampleSize/(sampleSize+8),eventCount/(eventCount+3));
  return {difference,confidence};
}

export function scaleColor(value, descriptive=false, confidence=1) {
  const high = descriptive ? 'orange' : 'green';
  const low = descriptive ? 'blue' : 'red';
  const color = value >= 0 ? high : low;
  const strength = Math.min(1,Math.abs(value))**1.5 * confidence;
  return 'color-mix(in srgb,var(--bench-'+color+') '+Math.round(strength*100)+'%,var(--bench-neutral))';
}
