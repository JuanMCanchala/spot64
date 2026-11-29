import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiClient, ensurePlayerAuthorization, getOrCreatePlayerId } from '../api/client';
import { GamesListScreen } from './GamesListScreen';

vi.mock('../api/client', () => ({
  ApiClient: { getPlayerGames: vi.fn() },
  ensurePlayerAuthorization: vi.fn(),
  getOrCreatePlayerId: vi.fn(),
}));

describe('GamesListScreen', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(getOrCreatePlayerId).mockReturnValue('player-1');
    vi.mocked(ensurePlayerAuthorization).mockResolvedValue('player-1');
  });

  it('lists every returned game and opens the selected game', async () => {
    vi.mocked(ApiClient.getPlayerGames).mockResolvedValue({
      items: [{ variant: 'chess', id: 'game-1', white: 'Alice', black: 'Bob', result: '1-0', date: '2026.07.28', created_at: '2026-07-28T12:00:00Z', diagnosis_count: 2 }],
      next_cursor: null,
    });
    const onOpenGame = vi.fn();

    render(<GamesListScreen onOpenGame={onOpenGame} onImportGames={vi.fn()} />);

    await waitFor(() => expect(screen.getByRole('button', { name: /Alice vs Bob/ })).toBeInTheDocument());
    expect(screen.getByRole('button', { name: /Alice vs Bob/ }).closest('tr')).toHaveTextContent('2026');
    expect(screen.getByRole('button', { name: /Alice vs Bob/ }).closest('tr')).toHaveTextContent('2 lessons');
    expect(ApiClient.getPlayerGames).toHaveBeenCalledWith('player-1');
    fireEvent.click(screen.getByRole('button', { name: /Alice vs Bob/ }));
    expect(onOpenGame).toHaveBeenCalledWith('game-1');
  });

  it('labels a variant game as not analysed instead of counting diagnoses', async () => {
    vi.mocked(ApiClient.getPlayerGames).mockResolvedValue({
      items: [
        { variant: 'crazyhouse', id: 'game-1', white: 'Alice', black: 'Bob', result: '1-0', date: '2026.07.28', created_at: '2026-07-28T12:00:00Z', diagnosis_count: 0 },
        { variant: 'Bughouse', id: 'game-2', white: 'Carol', black: 'Dan', result: '0-1', date: '2026.07.29', created_at: '2026-07-29T12:00:00Z', diagnosis_count: 0 },
      ],
      next_cursor: null,
    });
    render(<GamesListScreen onOpenGame={vi.fn()} onImportGames={vi.fn()} />);
    expect((await screen.findByRole('button', { name: /Alice vs Bob/ })).closest('tr')).toHaveTextContent('Crazyhouse, not analysed');
    expect(screen.getByRole('button', { name: /Alice vs Bob/ }).closest('tr')).not.toHaveTextContent('diagnoses');
    expect(screen.getByRole('button', { name: /Carol vs Dan/ }).closest('tr')).toHaveTextContent('Bughouse, not analysed');
  });

  it('offers username import when there are no games yet', async () => {
    vi.mocked(ApiClient.getPlayerGames).mockResolvedValue({ items: [], next_cursor: null });
    const onImportGames = vi.fn();

    render(<GamesListScreen onOpenGame={vi.fn()} onImportGames={onImportGames} />);

    expect(await screen.findByText(/Lichess or Chess\.com games by username/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Import games by username' }));
    expect(onImportGames).toHaveBeenCalledOnce();
  });

  it.each([
    ['2013.01.??', '2013'],
    ['????.??.??', null],
  ] as const)('does not replace partial PGN date %s with the import date', async (date, knownYear) => {
    vi.mocked(ApiClient.getPlayerGames).mockResolvedValue({
      items: [{ variant: 'chess', id: 'partial-date', white: 'Alice', black: 'Bob', result: '1-0', date, created_at: '2026-11-14T12:00:00Z', diagnosis_count: 0 }],
      next_cursor: null,
    });
    render(<GamesListScreen onOpenGame={vi.fn()} onImportGames={vi.fn()} />);
    const game = (await screen.findByRole('button', { name: /Alice vs Bob/ })).closest('tr')!;
    expect(game).not.toHaveTextContent('2026');
    if (knownYear) expect(game).toHaveTextContent(knownYear);
    else expect(game).not.toHaveTextContent(/\d{4}/);
  });

  const game = (id: string, white: string, black: string, result: string, date: string, diagnosis_count = 0, variant = 'chess') =>
    ({ id, white, black, result, date, diagnosis_count, variant, created_at: '2026-07-28T12:00:00Z' });
  const names = () => screen.getAllByRole('button', { name: / vs / }).map(button => button.getAttribute('aria-label'));

  it('sorts by a column, keeps unknown dates last and says the direction', async () => {
    vi.mocked(ApiClient.getPlayerGames).mockResolvedValue({ next_cursor: null, items: [
      game('1', 'Bo', 'Cy', '1-0', '????.??.??'), game('2', 'Al', 'Di', '0-1', '2024.05.01'), game('3', 'Ed', 'Al', '1/2-1/2', '2026.01.??', 3),
    ] });
    render(<GamesListScreen onOpenGame={vi.fn()} onImportGames={vi.fn()} />);
    const date = await screen.findByRole('button', { name: 'Date' });
    fireEvent.click(date);
    expect(names()).toEqual(['Ed vs Al', 'Al vs Di', 'Bo vs Cy']);
    expect(screen.getByRole('columnheader', { name: 'Date' })).toHaveAttribute('aria-sort', 'descending');
    fireEvent.click(date);
    expect(names()).toEqual(['Al vs Di', 'Ed vs Al', 'Bo vs Cy']);
    fireEvent.click(screen.getByRole('button', { name: 'White' }));
    expect(names()).toEqual(['Al vs Di', 'Bo vs Cy', 'Ed vs Al']);
    fireEvent.click(screen.getByRole('button', { name: 'Clear' }));
    expect(names()).toEqual(['Bo vs Cy', 'Al vs Di', 'Ed vs Al']);
  });

  it('filters by player, result and lessons, and loads every page first', async () => {
    vi.mocked(ApiClient.getPlayerGames)
      .mockResolvedValueOnce({ next_cursor: 'page-2', items: [game('1', 'player-1', 'José', '1-0', '2026.01.01', 1)] })
      .mockResolvedValueOnce({ next_cursor: null, items: [game('2', 'Jose', 'player-1', '1-0', '2025.01.01'), game('3', 'Al', 'Di', '*', '2025.01.01')] });
    render(<GamesListScreen onOpenGame={vi.fn()} onImportGames={vi.fn()} />);
    fireEvent.change(await screen.findByRole('searchbox'), { target: { value: 'jose' } });
    await waitFor(() => expect(names()).toEqual(['You (White) vs José', 'Jose vs You (Black)']));
    expect(ApiClient.getPlayerGames).toHaveBeenCalledTimes(2);
    expect(screen.getByRole('status')).toHaveTextContent('2 of 3 games');
    fireEvent.change(screen.getByRole('combobox', { name: 'Result' }), { target: { value: 'won' } });
    expect(names()).toEqual(['You (White) vs José']);
    fireEvent.change(screen.getByRole('combobox', { name: 'Lessons' }), { target: { value: 'without' } });
    expect(screen.getByText('No game matches these filters.')).toBeInTheDocument();
  });

  it('keeps the loaded games when a later page fails, and retries it', async () => {
    vi.mocked(ApiClient.getPlayerGames)
      .mockResolvedValueOnce({ next_cursor: 'page-2', items: [game('1', 'Al', 'Bo', '1-0', '2026.01.01')] })
      .mockRejectedValueOnce(new Error('Server busy'))
      .mockResolvedValueOnce({ next_cursor: null, items: [game('2', 'Cy', 'Di', '1-0', '2026.01.01')] });
    render(<GamesListScreen onOpenGame={vi.fn()} onImportGames={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Load more games' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Server busy');
    expect(names()).toEqual(['Al vs Bo']);
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    await waitFor(() => expect(names()).toEqual(['Al vs Bo', 'Cy vs Di']));
  });

  it('moves between the games with the keyboard', async () => {
    vi.mocked(ApiClient.getPlayerGames).mockResolvedValue({ next_cursor: null, items: [game('1', 'Al', 'Bo', '1-0', '2026.01.01'), game('2', 'Cy', 'Di', '1-0', '2026.01.01')] });
    render(<GamesListScreen onOpenGame={vi.fn()} onImportGames={vi.fn()} />);
    const first = await screen.findByRole('button', { name: 'Al vs Bo' });
    fireEvent.keyDown(document.body, { key: '/' });
    const search = screen.getByRole('searchbox');
    expect(search).toHaveFocus();
    fireEvent.keyDown(search, { key: 'ArrowDown' });
    expect(first).toHaveFocus();
    fireEvent.keyDown(first, { key: 'ArrowDown' });
    expect(screen.getByRole('button', { name: 'Cy vs Di' })).toHaveFocus();
    fireEvent.keyDown(document.activeElement!, { key: 'Home' });
    fireEvent.keyDown(first, { key: 'ArrowUp' });
    expect(search).toHaveFocus();
  });
});
