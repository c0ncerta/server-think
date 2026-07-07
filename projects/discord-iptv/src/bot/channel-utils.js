function isSendableTextChannel(channel, clientUserId, expectedTextType) {
  if (!channel || channel.type !== expectedTextType || typeof channel.send !== 'function') {
    return false;
  }

  if (!channel.permissionsFor || !clientUserId) {
    return true;
  }

  const permissions = channel.permissionsFor(clientUserId);
  if (!permissions || typeof permissions.has !== 'function') {
    return true;
  }

  return permissions.has('SendMessages');
}

function selectNotificationChannel({
  channels,
  preferredChannelId,
  clientUserId,
  expectedTextType
}) {
  const channelList = Array.from(channels || []);

  if (preferredChannelId) {
    const preferred = channelList.find((channel) => channel.id === preferredChannelId);
    if (isSendableTextChannel(preferred, clientUserId, expectedTextType)) {
      return preferred;
    }
  }

  return (
    channelList.find((channel) =>
      isSendableTextChannel(channel, clientUserId, expectedTextType)
    ) || null
  );
}

module.exports = {
  isSendableTextChannel,
  selectNotificationChannel
};
