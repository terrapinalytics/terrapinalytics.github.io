const measurementId = '';
let tag;

if (measurementId && window.self === window.top &&
    window.location.hostname === 'terrapinalytics.github.io') {
  window.dataLayer ??= [];
  tag = function () {
    window.dataLayer.push(arguments);
  };
  tag('js', new Date());
  tag('config', measurementId);

  const script = document.createElement('script');
  script.async = true;
  script.src = 'https://www.googletagmanager.com/gtag/js?id=' + encodeURIComponent(measurementId);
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
  tag('event', 'game_view', {game_id: gameId, game_status: gameStatus});
}
