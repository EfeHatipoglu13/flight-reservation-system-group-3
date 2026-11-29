"""Seat map helpers.

Seats are not stored as separate rows: the seat map of a flight is derived
from the aircraft's number of business and economy seats.
    business rows : 4 seats per row  (A C  D F)
    economy rows  : 6 seats per row  (A B C  D E F)
Example: 12 business + 168 economy seats -> rows 1-3 business, rows 4-31 economy.
"""
BUSINESS_LETTERS = ["A", "C", "D", "F"]
ECONOMY_LETTERS = ["A", "B", "C", "D", "E", "F"]


def seat_rows(business_seats, economy_seats):
    """Return [(row_number, cabin, [seat labels]), ...]."""
    rows, row = [], 1
    for cabin, total, letters in (("BUSINESS", business_seats, BUSINESS_LETTERS),
                                  ("ECONOMY", economy_seats, ECONOMY_LETTERS)):
        remaining = total
        while remaining > 0:
            used = letters[:min(len(letters), remaining)]
            rows.append((row, cabin, [f"{row}{letter}" for letter in used]))
            remaining -= len(used)
            row += 1
    return rows


def seats_of_cabin(business_seats, economy_seats, cabin):
    return [seat for _, c, seats in seat_rows(business_seats, economy_seats) if c == cabin for seat in seats]


def seat_map(business_seats, economy_seats, taken):
    """Seat map for the template: one column per row, letters F..A from top to bottom."""
    columns = []
    for row, cabin, seats in seat_rows(business_seats, economy_seats):
        cells = {}
        for letter in ECONOMY_LETTERS:
            label = f"{row}{letter}"
            if label in seats:
                cells[letter] = {"label": label, "taken": label in taken}
            else:
                cells[letter] = None            # no seat at this position (business rows)
        columns.append({"row": row, "cabin": cabin, "cells": cells})
    return columns
