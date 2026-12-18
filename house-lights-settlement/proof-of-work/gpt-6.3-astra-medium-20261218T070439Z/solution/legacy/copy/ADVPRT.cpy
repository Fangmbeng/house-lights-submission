       1594-FORMAT-STUB.
           MOVE SPACES TO WS-AD-STUB.
           MOVE AD-REFERENCE TO WS-AD-SERIAL.
           MOVE WS-AD-SERIAL TO WS-AD-TICKET.
           MOVE AD-SLOT TO WS-AD-SLOT.
           MOVE AD-REVISION TO WS-AD-REV.
           EVALUATE AD-FORM
               WHEN 'A'
                   STRING AD-VENUE '/' WS-AD-TICKET
                       DELIMITED BY SIZE INTO WS-AD-ID
                   MOVE AD-PRINCIPAL TO WS-AD-A1
                   MOVE AD-BASIS TO WS-AD-A2
                   MOVE WS-AD-A1 TO WS-AD-AMOUNT
                   MOVE WS-AD-A2 TO WS-AD-VOLUME
               WHEN 'B'
                   STRING AD-VENUE '-' AD-BANK WS-AD-SLOT
                          '-' WS-AD-REV
                       DELIMITED BY SIZE INTO WS-AD-ID
                   MOVE AD-PRINCIPAL TO WS-AD-B1
                   MOVE AD-BASIS TO WS-AD-B2
                   MOVE WS-AD-B1 TO WS-AD-AMOUNT
                   MOVE WS-AD-B2 TO WS-AD-VOLUME
               WHEN 'C'
                   STRING WS-AD-TICKET ' ' AD-VENUE
                       DELIMITED BY SIZE INTO WS-AD-ID
                   MOVE AD-PRINCIPAL TO WS-AD-C1
                   MOVE AD-BASIS TO WS-AD-C2
                   MOVE WS-AD-C1 TO WS-AD-AMOUNT
                   MOVE WS-AD-C2 TO WS-AD-VOLUME
               WHEN 'D'
                   STRING AD-BANK ':' WS-AD-SLOT ':' WS-AD-REV
                          ' ' AD-VENUE
                       DELIMITED BY SIZE INTO WS-AD-ID
                   MOVE AD-PRINCIPAL TO WS-AD-D1
                   MOVE AD-BASIS TO WS-AD-D2
                   MOVE WS-AD-D1 TO WS-AD-AMOUNT
                   MOVE WS-AD-D2 TO WS-AD-VOLUME
           END-EVALUATE.
