       01  FEE-REC.
           05  FEE-CODE                PIC X(4).
           05  FEE-PER-TICKET          PIC 9V99.
           05  FEE-TIER-COUNT          PIC 9.
           05  FEE-TIER                OCCURS 3 TIMES.
               10  FEE-TIER-LIMIT      PIC 9(7)V99.
               10  FEE-TIER-PCT        PIC V9(4).
           05  FEE-CAP                 PIC 9(5)V99.
           05  FEE-FLOOR               PIC 9(3)V99.
           05  FEE-REFUND-PCT          PIC V9(4).
           05  FEE-CB-FEE              PIC 9(2)V99.
