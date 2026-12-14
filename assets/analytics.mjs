const containerId = 'GTM-WQR24479';
// Route game events to the GA4 destination already published in this container.
const measurementId = 'G-SM6D7QFFD7';
let tag;

if (window.self === window.top &&
    window.location.hostname === 'terrapinalytics.github.io') {
  window.dataLayer ??= [];
  tag = function () {
    window.dataLayer.push(arguments);
  };
  window.dataLayer.push({'gtm.start': Date.now(), event: 'gtm.js'});

  const script = document.createElement('script');
  script.async = true;
  script.src = 'https://www.googletagmanager.com/gtm.js?id=' + encodeURIComponent(containerId);
  document.head.append(script);
}

const gameViews = new Set();

export function trackGameView(eventId, state) {
  const gameStatus = {pre: 'pregame', in: 'live', post: 'replay'}[state];
  const gameId = String(eventId);
  if (!tag || !gameStatus || !/^\d+$/.test(gameId)) return;
  const key = gameId + '/' + gameStatus;
  if (gameViews.has(key)) return;

  gameViews.add(key);
  tag('event', 'game_view', {send_to: measurementId, game_id: gameId, game_status: gameStatus});
}
