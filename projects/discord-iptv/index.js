const { getConfigWarnings, loadConfig } = require('./src/config');
const BotControl = require('./src/bot/bot');
const StreamEngine = require('./src/streamer/streamer');
const { MatchScheduler } = require('./src/utils/scheduler');
const { writeHealthSnapshot } = require('./src/utils/health');

const HEALTH_INTERVAL_MS = 15000;

let activeConfig = null;
let activeBotControl = null;
let shutdownPromise = null;

async function shutdown(signal) {
  if (shutdownPromise) {
    return shutdownPromise;
  }

  shutdownPromise = (async () => {
    console.log(`Apagando la aplicación por ${signal}...`);

    try {
      await activeBotControl?.stop?.();
    } catch (error) {
      console.error('Error durante el apagado ordenado:', error.message || error);
    }

    try {
      if (activeConfig && activeBotControl) {
        writeHealthSnapshot(activeConfig, activeBotControl.getHealthSnapshot());
      }
    } catch (error) {
      console.error('No se pudo escribir el snapshot final de salud:', error.message || error);
    }
  })();

  return shutdownPromise;
}

for (const signal of ['SIGINT', 'SIGTERM']) {
  process.on(signal, () => {
    shutdown(signal)
      .catch((error) => {
        console.error(`Fallo al apagar tras ${signal}:`, error.message || error);
        process.exitCode = 1;
      })
      .finally(() => {
        process.exit();
      });
  });
}

async function main() {
  console.log('Iniciando el bot de Discord IPTV...');

  const config = loadConfig();
  activeConfig = config;
  console.log('Configuración cargada.');
  const warnings = getConfigWarnings(config);
  warnings.forEach((warning) => console.warn(`Aviso: ${warning}`));

  const streamEngine = new StreamEngine(config);
  console.log('Verificando FFmpeg...');
  streamEngine.checkFfmpeg();
  console.log('FFmpeg listo. Arrancando self-bot de streaming...');
  await streamEngine.login();

  // Secondary streamer (optional)
  let streamEngine2 = null;
  if (config.secondaryStreamer) {
    const secondaryConfig = {
      ...config,
      discordUserToken: config.secondaryStreamer.discordUserToken,
      streamWidth: config.secondaryStreamer.streamWidth,
      streamHeight: config.secondaryStreamer.streamHeight,
      streamFps: config.secondaryStreamer.streamFps,
      streamFallbackFps: config.secondaryStreamer.streamFallbackFps,
      streamBitrateKbps: config.secondaryStreamer.streamBitrateKbps,
      streamMaxBitrateKbps: config.secondaryStreamer.streamMaxBitrateKbps,
      streamReadrateInitialBurst: config.secondaryStreamer.streamReadrateInitialBurst
    };
    streamEngine2 = new StreamEngine(secondaryConfig);
    streamEngine2.checkFfmpeg();
    console.log('Arrancando self-bot secundario (720p)...');
    await streamEngine2.login();
    console.log('Self-bot secundario listo.');
  }

  const botControl = new BotControl({ config, streamEngine, streamEngine2 });
  activeBotControl = botControl;
  console.log('Self-bot listo. Arrancando bot de control...');
  await botControl.start();

  const scheduler = new MatchScheduler({
    config,
    onMatchPreflight: (match) => botControl.preflightMatch(match),
    onMatchDue: (match) => botControl.autoStreamMatch(match),
    onMatchesRefreshed: (matches) => botControl.refreshDailyMessages(matches),
    initialState: botControl.getPersistedSchedulerState(),
    onStateChange: (state) => botControl.updateSchedulerState(state),
    onOperationalAlert: ({ key, message }) => botControl.sendDedupedOpsAlert(`scheduler:${key}`, message),
    isMatchManaged: (match) => botControl.isMatchAlreadyManaged(match?.id)
  });

  botControl.attachScheduler(scheduler);
  console.log('Bot de control listo. Iniciando scheduler...');
  await scheduler.start();

  const writeHealth = () => writeHealthSnapshot(config, botControl.getHealthSnapshot());
  writeHealth();
  setInterval(writeHealth, HEALTH_INTERVAL_MS).unref();

  console.log('Programación automática de partidos activada.');
}

main().catch((error) => {
  console.error('No se pudo iniciar la aplicación:', error.message);
  process.exitCode = 1;
});
