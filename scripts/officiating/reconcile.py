from collections import defaultdict

def reconcile(games, players):
    """Drop excess unknown events only when all named types and both PF totals agree."""
    totals = defaultdict(lambda: [0]*7)
    for row in players:
        counts = totals[row['g'], row['t']]
        if len(row['ct']) != 7 or sum(row['ct']) != row['c']:
            raise ValueError('Invalid player counts')
        for i, value in enumerate(row['ct']):
            counts[i] += value
    for game in games:
        if game['clean']:
            continue
        sides = {}
        for side in 'ha':
            key = game['id'], game[side]
            original = game[side+'t']
            counted = totals.get(key)
            if (not counted or sum(counted) != game[side+'f'] or
                    counted[:-1] != original[:-1] or counted[-1] > original[-1]):
                break
            sides[side+'t'] = counted
        if len(sides)==2 and any(game[k]!=v for k,v in sides.items()):
            game['unmatchedUnknown'] = [game[k][-1]-v[-1] for k,v in sides.items()]
            game.update(sides, clean=True)
