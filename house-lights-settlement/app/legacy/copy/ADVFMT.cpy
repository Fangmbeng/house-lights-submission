       01  WS-AD-STUB.
           05  WS-AD-ID                PIC X(14).
           05  WS-AD-AMOUNT            PIC X(14).
           05  WS-AD-VOLUME            PIC X(14).
       01  WS-AD-PRINT.
           05  WS-AD-SERIAL            PIC 9(6).
           05  WS-AD-TICKET            PIC 9/99/999.
           05  WS-AD-SLOT              PIC Z9.
           05  WS-AD-REV               PIC ZZ9.
           05  WS-AD-A1                PIC $$$,$$9.99CR.
           05  WS-AD-A2                PIC $$$,$$$,$$9.99.
           05  WS-AD-B1                PIC ***,**9.99DB.
           05  WS-AD-B2                PIC ZZZ,ZZ9.99-
                                       BLANK WHEN ZERO.
           05  WS-AD-C1                PIC +ZZZ,ZZ9.99.
           05  WS-AD-C2                PIC ZZZ,ZZZ,ZZ9.9-.
           05  WS-AD-D1                PIC ZZZ,ZZ9.99-
                                       BLANK WHEN ZERO.
           05  WS-AD-D2                PIC ***,***,**9DB.
