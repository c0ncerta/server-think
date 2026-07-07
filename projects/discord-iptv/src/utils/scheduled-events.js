function isFixedProgramEvent(event) {
  return event?.kind === 'fixed_program';
}

function getEventTitle(event) {
  if (!event) {
    return 'Evento';
  }

  if (event.title && String(event.title).trim()) {
    return String(event.title).trim();
  }

  const homeTeam = event.homeTeam ? String(event.homeTeam).trim() : '';
  const awayTeam = event.awayTeam ? String(event.awayTeam).trim() : '';

  if (homeTeam && awayTeam) {
    return `${homeTeam} vs ${awayTeam}`;
  }

  if (homeTeam) {
    return homeTeam;
  }

  if (awayTeam) {
    return awayTeam;
  }

  return 'Evento';
}

function getEventDisplayMatchup(event) {
  if (isFixedProgramEvent(event)) {
    return getEventTitle(event);
  }

  const homeTeam = event?.homeTeam ? String(event.homeTeam).trim() : 'Local';
  const awayTeam = event?.awayTeam ? String(event.awayTeam).trim() : 'Visitante';
  return `${homeTeam} vs ${awayTeam}`;
}

function getEventCompetitionLabel(event) {
  if (!event) {
    return 'Otra';
  }

  if (event.competition && String(event.competition).trim()) {
    return String(event.competition).trim();
  }

  if (event.category && String(event.category).trim()) {
    return String(event.category).trim();
  }

  return isFixedProgramEvent(event) ? 'Programas' : 'Otra';
}

function getEventChannelName(event) {
  if (event?.channelName && String(event.channelName).trim()) {
    return String(event.channelName).trim();
  }

  return getEventTitle(event);
}

module.exports = {
  isFixedProgramEvent,
  getEventTitle,
  getEventDisplayMatchup,
  getEventCompetitionLabel,
  getEventChannelName
};
