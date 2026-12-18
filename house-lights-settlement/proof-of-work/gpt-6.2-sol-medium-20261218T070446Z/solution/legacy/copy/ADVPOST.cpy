       1591-LOAD-ADVICE.
           INITIALIZE WS-ADVANCES.
           OPEN INPUT ADVICE-FILE.
           MOVE 'N' TO WS-EOF-SW.
           PERFORM UNTIL END-OF-FILE
               READ ADVICE-FILE
                   AT END SET END-OF-FILE TO TRUE
                   NOT AT END PERFORM 1592-MATCH-ADVICE
               END-READ
           END-PERFORM.
           CLOSE ADVICE-FILE.

       1592-MATCH-ADVICE.
           SEARCH ALL WS-VEN-ENTRY
               AT END
                   MOVE 'W26' TO WS-EXC-CODE
                   MOVE 'ADVANCE - UNKNOWN VENUE' TO WS-EXC-TEXT
                   PERFORM 1593-ADVICE-WARNING
                   EXIT PARAGRAPH
               WHEN VT-ID (VX) = AD-VENUE CONTINUE
           END-SEARCH.
           SET ABX TO AD-BANK.
           SET ASX TO AD-SLOT.
           PERFORM 1594-FORMAT-STUB.
           EVALUATE TRUE
               WHEN AD-REVISION <= AT-LAST (ABX ASX)
                   MOVE 'W27' TO WS-EXC-CODE
                   MOVE 'ADVANCE - STALE ADVICE' TO WS-EXC-TEXT
               WHEN AT-LAST (ABX ASX) > ZERO AND
                    AT-VENUE (ABX ASX) NOT = AD-VENUE
                   MOVE 'W28' TO WS-EXC-CODE
                   MOVE 'ADVANCE - VENUE CONFLICT' TO WS-EXC-TEXT
               WHEN AD-STUB NOT = WS-AD-STUB
                   MOVE 'W29' TO WS-EXC-CODE
                   MOVE 'ADVANCE - STUB MISMATCH' TO WS-EXC-TEXT
               WHEN OTHER
                   COMPUTE VT-ADVANCE (VX) = VT-ADVANCE (VX)
                       + AD-PRINCIPAL - AT-PRINCIPAL (ABX ASX)
                   MOVE AD-REVISION TO AT-LAST (ABX ASX)
                   MOVE AD-VENUE TO AT-VENUE (ABX ASX)
                   MOVE AD-PRINCIPAL TO AT-PRINCIPAL (ABX ASX)
                   MOVE 1 TO VT-ADV-LINES (VX)
                   ADD 1 TO VT-ADV-COUNT (VX)
                   IF VT-HAS-CARRY (VX) = 'N'
                       MOVE 'Y' TO VT-HAS-CARRY (VX)
                       MOVE WS-BUS-DATE TO VT-CARRY-DATE (VX)
                   END-IF
                   EXIT PARAGRAPH
           END-EVALUATE.
           PERFORM 1593-ADVICE-WARNING.

       1593-ADVICE-WARNING.
           MOVE AD-REFERENCE TO WS-EXC-ID.
           MOVE AD-VENUE TO WS-EXC-VENUE.
           MOVE AD-PRINCIPAL TO WS-ED-AMT-S.
           MOVE WS-ED-AMT-S TO WS-EXC-AMT.
           PERFORM 2950-WARN.
