"""Verify a named defender in a reviewed line with the opponent to move."""

import chess


def guards(board: chess.Board, defender: int, target: int) -> bool:
    """Can this piece take back if the side to move captures its teammate?"""
    if target not in board.attacks(defender):
        return False
    captures = list(board.generate_legal_captures(to_mask=chess.BB_SQUARES[target]))
    if board.ep_square == target + (8 if board.turn else -8):
        captures.extend(board.generate_legal_ep())
    if not captures:
        if board.piece_type_at(defender) == chess.KING:
            return not board.is_attacked_by(board.turn, target)
        return target in board.pin(not board.turn, defender)
    for capture in captures:
        reply = board.copy(stack=False)
        reply.push(capture)
        if not any(
            reply.generate_legal_captures(
                chess.BB_SQUARES[defender], chess.BB_SQUARES[capture.to_square]
            )
        ):
            return False
    return True
