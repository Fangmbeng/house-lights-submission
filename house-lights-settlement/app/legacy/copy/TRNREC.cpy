       01  TRN-REC.
           05  TRN-ID                  PIC X(10).
           05  TRN-VENUE               PIC X(5).
           05  TRN-SHOW-DATE           PIC 9(8).
           05  TRN-SHOW-TIME           PIC 9(4).
           05  TRN-TYPE                PIC X.
               88  TRN-SALE                    VALUE 'S'.
               88  TRN-REFUND                  VALUE 'R'.
               88  TRN-CHARGEBACK              VALUE 'C'.
               88  TRN-COMP                    VALUE 'K'.
               88  TRN-EXCHANGE                VALUE 'X'.
               88  TRN-TYPE-VALID              VALUE 'S' 'R' 'C'
                                                     'K' 'X'.
           05  TRN-QTY                 PIC 9(3).
           05  TRN-AMOUNT              PIC S9(7)V99
                                       SIGN LEADING SEPARATE.
           05  TRN-AMOUNT-X REDEFINES TRN-AMOUNT
                                       PIC X(10).
           05  TRN-CHANNEL             PIC X(2).
           05  TRN-QUOTE.
               10  TRN-DESK            PIC 99.
               10  TRN-RATE            PIC 9V9(4).
