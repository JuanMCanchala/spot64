import type { BotResultsSample, StrengthRead } from '../api/types';
import { DECLARED_LEVEL_LABELS } from './OnboardingCard';
import { FeltPlate, LongList, Rules } from './Study';
import './Strength.css';

function sampleText(sample: BotResultsSample): string {
  return `${sample.sample_size} games: ${sample.wins} wins, ${sample.draws} draws, ${sample.losses} losses`;
}

export function StrengthSummary({ strength }: { strength: StrengthRead }) {
  const botGames = strength.bot_cohorts.reduce((total, cohort) => total + cohort.sample_size, 0);
  return <div className="strength-summary">
    <FeltPlate label="Strength in figures" figures={[
      { label: 'Spot64 puzzle rating', value: Math.round(strength.puzzle_rating), note: `${strength.puzzle_provisional ? 'Provisional, ' : ''}${strength.puzzle_rated_count} rated ${strength.puzzle_rated_count === 1 ? 'puzzle' : 'puzzles'}` },
      { label: 'Bot games', value: botGames, note: botGames ? 'Eligible results' : 'Not enough data' },
      { label: 'Suggested bot level', value: strength.suggested_bot_level ?? '–', note: strength.suggested_bot_level === null ? 'None yet' : 'A starting choice' },
    ]} />
    <section>
      <h3>Declared experience and bot suggestion</h3>
      <p>Declared level: {strength.declared_level ? DECLARED_LEVEL_LABELS[strength.declared_level] : 'Not declared'}.</p>
      <p>Suggested bot level: {strength.suggested_bot_level ?? 'None yet'}. A starting choice, not measured chess strength.</p>
    </section>
    <section>
      <h3>Puzzle Elo and event trend</h3>
      {strength.puzzle_events.length ? <LongList items={[...strength.puzzle_events].reverse()} noun="rating events" limit={5}>{shown => <ol className="rating-events" aria-label="Puzzle rating events">
        {shown.map(event => <li key={event.sequence}>
          Event {event.sequence}: {Math.round(event.before)} to {Math.round(event.after)} ({event.after - event.before >= 0 ? '+' : ''}{Math.round(event.after) - Math.round(event.before)}); score {event.score}.
        </li>)}
      </ol>}</LongList> : <p>No rated puzzle events yet.</p>}
      <Rules><p>Initial 1200; K-factor 32; provisional for the first 20 rated puzzles. This separate practice scale is not chess, FIDE or site Elo, and is not theme mastery.</p></Rules>
    </section>
    <section>
      <h3>Bot results by level, policy and time control</h3>
      {strength.bot_cohorts.length ? <ul className="bot-cohorts">{strength.bot_cohorts.map(cohort => <li key={`${cohort.provider}-${cohort.bot_level}-${cohort.bot_policy_version}-${cohort.time_control ? `${cohort.time_control.initial_seconds}+${cohort.time_control.increment_seconds}` : 'untimed'}`}>
        <h4>{cohort.engine} level {cohort.bot_level} · policy {cohort.bot_policy_version} · {cohort.time_control ? `${cohort.time_control.initial_seconds}s + ${cohort.time_control.increment_seconds}s increment` : 'Untimed'}</h4>
        <p>Total sample: {sampleText(cohort)}.</p>
        <p>Latest five: {sampleText(cohort.latest)}.</p>
        <p>Previous five: {sampleText(cohort.previous)}.</p>
        <p>Trend: {cohort.trend === 'insufficient_data' ? 'Insufficient data (five games in each window required)' : cohort.trend}.</p>
      </li>)}</ul> : <p>No eligible bot results yet.</p>}
      <Rules><p>{strength.disclosure}</p>
      <p>Relative bot results are not human Elo. Levels never change automatically. Legacy v1(unstamped) results are separate from stamped policy cohorts. No recorded hints does not certify no takebacks or external help.</p></Rules>
    </section>
  </div>;
}
