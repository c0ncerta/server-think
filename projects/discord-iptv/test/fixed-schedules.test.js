const test = require('node:test');
const assert = require('node:assert/strict');

const {
  buildTodayFixedEvents,
  normalizeDayOfWeek,
  resolveUtcDateForLocalSchedule
} = require('../src/utils/fixed-schedules');

test('normalizeDayOfWeek acepta lunes en castellano', () => {
  assert.equal(normalizeDayOfWeek('lunes'), 1);
  assert.equal(normalizeDayOfWeek('Monday'), 1);
});

test('resolveUtcDateForLocalSchedule convierte 21:45 Europe/Madrid a UTC', () => {
  const utcDate = resolveUtcDateForLocalSchedule('2026-04-13', '21:45', 'Europe/Madrid');
  assert.equal(utcDate, '2026-04-13T19:45:00.000Z');
});

test('buildTodayFixedEvents genera la ocurrencia semanal de La Isla', () => {
  const events = buildTodayFixedEvents(
    {
      timeZone: 'Europe/Madrid',
      fixedSchedulesPath: '/project/config/fixed-schedules.json'
    },
    {
      now: new Date('2026-04-13T12:00:00.000Z'),
      fsModule: {
        readFileSync() {
          return JSON.stringify({
            events: [
              {
                id: 'la-isla-de-las-tentaciones',
                title: 'La Isla de las Tentaciones',
                dayOfWeek: 'lunes',
                time: '21:45',
                timeZone: 'Europe/Madrid',
                streamIds: ['840232'],
                preferredSlot: 'primary',
                enabled: true,
                category: 'Programas',
                channelName: 'La Isla de las Tentaciones',
                broadcasterName: 'Telecinco'
              }
            ]
          });
        }
      }
    }
  );

  assert.equal(events.length, 1);
  assert.equal(events[0].kind, 'fixed_program');
  assert.equal(events[0].title, 'La Isla de las Tentaciones');
  assert.equal(events[0].utcDate, '2026-04-13T19:45:00.000Z');
  assert.equal(events[0].preferredSlot, 'primary');
  assert.equal(events[0].streamCandidates[0].streamId, '840232');
});
