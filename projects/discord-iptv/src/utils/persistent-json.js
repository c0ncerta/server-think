const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');

function ensureDirectorySync(targetPath, fsModule = fs) {
  const directory = path.extname(targetPath) ? path.dirname(targetPath) : targetPath;
  fsModule.mkdirSync(directory, { recursive: true });
}

function readJsonFileSync(filePath, fallbackValue = null, fsModule = fs) {
  try {
    const raw = fsModule.readFileSync(filePath, 'utf8');
    return JSON.parse(raw);
  } catch (error) {
    if (error.code === 'ENOENT') {
      return fallbackValue;
    }

    throw error;
  }
}

function isJsonParseError(error) {
  return error instanceof SyntaxError;
}

function archiveCorruptJsonFile(filePath, fsModule = fs, now = new Date()) {
  const timestamp = now.toISOString().replace(/[:.]/g, '-');
  const archivedPath = `${filePath}.corrupt.${timestamp}`;
  fsModule.renameSync(filePath, archivedPath);
  return archivedPath;
}

function readJsonFileSyncRecovering(
  filePath,
  { fallbackValue = null, fsModule = fs, logger = console, now = new Date() } = {}
) {
  try {
    return readJsonFileSync(filePath, fallbackValue, fsModule);
  } catch (error) {
    if (!isJsonParseError(error)) {
      throw error;
    }

    let archivedPath = null;
    try {
      archivedPath = archiveCorruptJsonFile(filePath, fsModule, now);
    } catch (archiveError) {
      logger?.warn?.(
        `No se pudo archivar el JSON corrupto ${filePath}: ${archiveError.message || archiveError}`
      );
    }

    logger?.warn?.(
      archivedPath
        ? `JSON persistido corrupto en ${filePath}. Se usará fallback y el archivo roto se archivó en ${archivedPath}.`
        : `JSON persistido corrupto en ${filePath}. Se usará fallback, pero no se pudo archivar el archivo roto.`
    );
    return fallbackValue;
  }
}

function writeJsonFileSyncAtomic(filePath, value, fsModule = fs) {
  ensureDirectorySync(filePath, fsModule);
  const tempPath = `${filePath}.${process.pid}.${crypto.randomUUID()}.tmp`;
  const content = `${JSON.stringify(value, null, 2)}\n`;

  fsModule.writeFileSync(tempPath, content, 'utf8');
  fsModule.renameSync(tempPath, filePath);
}

module.exports = {
  ensureDirectorySync,
  readJsonFileSync,
  readJsonFileSyncRecovering,
  archiveCorruptJsonFile,
  writeJsonFileSyncAtomic
};
