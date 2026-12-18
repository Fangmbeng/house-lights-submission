       01  AJ-REC.
           05  AJ-ID                    PIC X(10).
           05  AJ-OWNER                 PIC X(5).
           05  AJ-DEST                  PIC X(5).
           05  AJ-ACTION                PIC X.
               88  AJ-AMEND                     VALUE 'A'.
               88  AJ-WITHDRAW                  VALUE 'W'.
               88  AJ-REISSUE                   VALUE 'R'.
           05  AJ-NUMBER                PIC 9(3) COMP-3.
           05  AJ-PREVIOUS              PIC 9(3) COMP-3.
           05  AJ-RECEIVED              PIC 9(4).
           05  AJ-QUANTITY              PIC S9(3) COMP-3.
           05  AJ-AMOUNT                PIC S9(7)V99 COMP-3.
