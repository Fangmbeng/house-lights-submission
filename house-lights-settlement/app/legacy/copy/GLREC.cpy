       01  GL-REC.
           05  GL-REC-TYPE             PIC X.
           05  GL-DATE                 PIC 9(8).
           05  GL-ACCOUNT              PIC X(6).
           05  GL-VENUE                PIC X(5).
           05  GL-AMOUNT               PIC S9(9)V99.
           05  GL-DESC                 PIC X(24).
       01  GL-TRAILER.
           05  GLT-REC-TYPE            PIC X.
           05  GLT-DATE                PIC 9(8).
           05  GLT-COUNT               PIC 9(6).
           05  GLT-DEBITS              PIC 9(11)V99.
           05  GLT-CREDITS             PIC 9(11)V99.
