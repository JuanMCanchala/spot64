import { useCallback, useEffect, useState } from 'react';
import { ApiClient, getActivePlayerId } from '../api/client';
import { OnboardingCard } from './OnboardingCard';
import { StrengthSummary } from './StrengthSummary';
import { HabitPanel } from './HabitPanel';
import { Panel } from './Primitives';
import { LongList, MeterTable, Rules } from './Study';
import { PatternRecurrencePanel } from './PatternRecurrencePanel';
import type {
  EvidenceReport,
  PatternsReport,
  PlayerProgressReport,
  ProfileInsightsRead,
  StrengthRead,
} from '../api/types';

export function ProfileScreen({ onNavigate }: { onNavigate?: (path: string) => void } = {}) {
  const [progress, setProgress] = useState<PlayerProgressReport | null>(null);
  const [evidence, setEvidence] = useState<EvidenceReport | null>(null);
  const [patterns, setPatterns] = useState<PatternsReport | null>(null);
  const [strength, setStrength] = useState<StrengthRead | null>(null);
  const [insights, setInsights] = useState<ProfileInsightsRead | null>(null);
  const [insightsError, setInsightsError] = useState<string | null>(null);
  const [insightsRequest, setInsightsRequest] = useState(0);
  const refreshInsights = useCallback(() => setInsightsRequest(value => value + 1), []);
  const [strengthError, setStrengthError] = useState<string | null>(null);
  const [strengthRequest, setStrengthRequest] = useState(0);
  const refreshStrength = useCallback(() => setStrengthRequest(value => value + 1), []);
  const [error, setError] = useState<string | null>(null);
  const playerId = getActivePlayerId();

  useEffect(() => {
    let cancelled = false;

    void Promise.all([
      ApiClient.getPlayerProgress(playerId),
      ApiClient.getPlayerEvidence(playerId),
      ApiClient.getPlayerPatterns(playerId),
    ])
      .then(([progressResponse, evidenceResponse, patternsResponse]) => {
        if (cancelled) return;
        setProgress(progressResponse);
        setEvidence(evidenceResponse);
        setPatterns(patternsResponse);
      })
      .catch((requestError: unknown) => {
        if (cancelled) return;
        setError(requestError instanceof Error ? requestError.message : 'Profile unavailable');
      });

    return () => {
      cancelled = true;
    };
  }, [playerId]);

  useEffect(() => {
    let cancelled = false;
    setStrengthError(null);
    void ApiClient.getPlayerStrength(playerId).then(result => {
      if (!cancelled) setStrength(result);
    }).catch(cause => {
      if (!cancelled) setStrengthError(cause instanceof Error ? cause.message : 'Strength report unavailable');
    });
    return () => { cancelled = true; };
  }, [playerId, strengthRequest]);

  useEffect(() => {
    let cancelled = false;
    setInsights(null);
    setInsightsError(null);
    void ApiClient.getPlayerInsights(playerId).then(result => {
      if (!cancelled) setInsights(result);
    }).catch(cause => {
      if (!cancelled) setInsightsError(cause instanceof Error ? cause.message : 'Game insights unavailable');
    });
    return () => { cancelled = true; };
  }, [playerId, insightsRequest]);

  return (
    <div className="profile-screen working-screen" data-testid="profile-screen">
      <section aria-label="Profile reports">
      {error ? <div role="alert" data-testid="profile-error">Profile unavailable: {error}</div>
        : !progress || !evidence || !patterns ? <p className="ui-loading" role="status">Loading profile...</p>
          : <>
      <header><p className="eyebrow">Your progress</p><h1>Profile</h1></header>
      <Panel title="Your strength record">
        {strengthError ? <div role="alert"><p>{strengthError}</p><button onClick={refreshStrength}>Retry strength report</button></div>
          : strength ? <StrengthSummary strength={strength} /> : <p role="status">Loading strength report…</p>}
      </Panel>
      <Panel title="Your game insights">
        {insightsError ? <div role="alert"><p>Game insights unavailable: {insightsError}</p><button onClick={refreshInsights}>Retry game insights</button></div>
          : insights ? <>
            <div className="insight-grid">
            {([
              ['Overall', [insights.overall]],
              ['By phase', insights.phases],
              ['By colour', insights.colours],
              ['By opening family', insights.openings],
            ] as const).map(([title, figures]) => <section key={title} aria-label={title}>
              <h3>{title}</h3>
              <MeterTable caption={title} columns={[title === 'Overall' ? 'Moves' : title.slice(3, 4).toUpperCase() + title.slice(4), 'Accuracy', 'Scored / eligible']}
                rows={figures.map(figure => ({
                  label: figure.label, share: figure.accuracy === null ? null : figure.accuracy / 100,
                  value: figure.accuracy === null ? 'Not enough data' : `${figure.accuracy.toFixed(1)}%`,
                  sample: `${figure.scored_moves} / ${figure.eligible_moves}`,
                }))} />
            </section>)}
            </div>
            <Rules><p>Spot64 accuracy pools scored owner moves, not game percentages or external-site accuracy.</p>
            <p>Phase uses the position before your move: opening is the first ten full moves;
              then endgame means combined non-pawn, non-king material ≤26 (Q=9, R=5, B=N=3), otherwise middlegame.</p></Rules>
            <h3>Time pressure</h3>
            <p>{insights.time_pressure.share === null ? 'Not enough data' : `${insights.time_pressure.share.toFixed(1)}%`}
              {' · '}{insights.time_pressure.pressure_moves} / {insights.time_pressure.valid_clock_moves} valid-clock owner moves at ≤30s recorded post-move clock.</p>
            <Rules title="Which clocks count"><p>Supported real-time TimeControl games only (each stage under 24 hours, no correspondence); clock coverage: {insights.time_pressure.valid_clock_moves} / {insights.time_pressure.eligible_moves} eligible owner moves.
              Clocks must match the stored mainline. Clockless data is unavailable, not zero.</p></Rules>
        </> : <p role="status">Loading game insights…</p>}
      </Panel>

      <div className="profile-records">
      <Panel title="Strengths and weaknesses">
        {progress.skills.length === 0 ? <p>Not enough data. Analyse a game or solve a lesson to see your skills.</p> : <MeterTable caption="Skills" columns={['Skill', 'Mastery', 'Uncertainty']}
          rows={[...progress.skills].sort((a, b) => a.mastery - b.mastery).map(skill => ({ label: skill.name, share: skill.mastery, value: skill.mastery.toFixed(2), sample: skill.uncertainty.toFixed(2) }))} />}
        <Rules><p>Skills include verified practice and eligible completed-game tactical successes. Review a game to inspect good-move proof and exclusions; “no in-app hint” does not establish absence of external help.</p>
        <p>New skills begin with a provisional (3, 2) seed, not a measurement of your ability. Observed evidence updates those priors; the internal profile rating is not a playing-strength estimate.</p></Rules>
      </Panel>

      <Panel title="Evidence">
        {evidence.evidence_items.length === 0 ? <p>No evidence collected yet.</p>
          : <LongList items={evidence.evidence_items} noun="evidence records">{shown => <ul className="evidence-list">
            {shown.map(item => <li key={item.evidence_id}><span>{item.claim}</span><span className="meta">{item.kind.replaceAll('_', ' ')}</span></li>)}
          </ul>}</LongList>}
      </Panel>
      </div>

      <OnboardingCard onNavigate={onNavigate} onChange={refreshStrength} />
      <HabitPanel playerId={playerId} patterns={patterns} onNavigate={onNavigate} />
      </>}
      </section>
      <PatternRecurrencePanel key={playerId} playerId={playerId} />
    </div>
  );
}
