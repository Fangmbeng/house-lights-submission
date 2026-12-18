       01  HDG-1.
           05  FILLER                  PIC X(24)
                                       VALUE 'HOUSE LIGHTS BOX OFFICE'.
           05  FILLER                  PIC X(30)   VALUE SPACES.
           05  FILLER                  PIC X(24)
                                       VALUE 'NIGHTLY VENUE SETTLEMENT'.
           05  FILLER                  PIC X(42)   VALUE SPACES.
           05  FILLER                  PIC X(5)    VALUE 'PAGE '.
           05  HDG-1-PAGE              PIC ZZZ9.

       01  HDG-2.
           05  FILLER                  PIC X(14)
                                       VALUE 'BUSINESS DATE '.
           05  HDG-2-DATE              PIC 99/99/9999.
           05  FILLER                  PIC X(6)    VALUE SPACES.
           05  FILLER                  PIC X(4)    VALUE 'RUN '.
           05  HDG-2-RUN               PIC 9(4).
           05  FILLER                  PIC X(6)    VALUE SPACES.
           05  HDG-2-SECTION           PIC X(40).

       01  HDG-3.
           05  FILLER                  PIC X(33)
               VALUE '  SHOW DATE TIME   SOLD COMP  REF'.
           05  FILLER                  PIC X(34)
               VALUE '       GROSS    REFUNDS  CHARGEBKS'.
           05  FILLER                  PIC X(31)
               VALUE '    NET SALES       TAX  ISSUED'.

       01  HDG-4.
           05  FILLER                  PIC X(2)    VALUE SPACES.
           05  FILLER                  PIC X(96)   VALUE ALL '-'.

       01  SHOW-LINE.
           05  FILLER                  PIC X(2)    VALUE SPACES.
           05  SL-SHOW-DATE            PIC 99/99/99.
           05  FILLER                  PIC X       VALUE SPACE.
           05  SL-SHOW-HH              PIC 99.
           05  FILLER                  PIC X       VALUE ':'.
           05  SL-SHOW-MI              PIC 99.
           05  FILLER                  PIC X(2)    VALUE SPACES.
           05  SL-SOLD                 PIC ZZZ9.
           05  FILLER                  PIC X       VALUE SPACE.
           05  SL-COMP                 PIC ZZZ9.
           05  FILLER                  PIC X       VALUE SPACE.
           05  SL-REF                  PIC ZZZ9.
           05  FILLER                  PIC X(2)    VALUE SPACES.
           05  SL-GROSS                PIC ZZZ,ZZ9.99.
           05  FILLER                  PIC X(2)    VALUE SPACES.
           05  SL-REFUNDS              PIC ZZ,ZZ9.99 BLANK WHEN ZERO.
           05  FILLER                  PIC X(2)    VALUE SPACES.
           05  SL-CHGBK                PIC ZZ,ZZ9.99 BLANK WHEN ZERO.
           05  FILLER                  PIC X(2)    VALUE SPACES.
           05  SL-NET                  PIC ZZZ,ZZ9.99-.
           05  FILLER                  PIC X(2)    VALUE SPACES.
           05  SL-TAX                  PIC Z,ZZ9.99-.
           05  FILLER                  PIC X(2)    VALUE SPACES.
           05  SL-ISSUED               PIC ZZZZ9.

       01  VEN-HDR-LINE.
           05  FILLER                  PIC X(6)    VALUE 'VENUE '.
           05  VH-ID                   PIC X(5).
           05  FILLER                  PIC X(2)    VALUE SPACES.
           05  VH-NAME                 PIC X(30).
           05  FILLER                  PIC X(7)    VALUE '  PLAN '.
           05  VH-PLAN                 PIC X(4).
           05  FILLER                  PIC X(8)    VALUE '  JURIS '.
           05  VH-JURIS                PIC X(4).
           05  FILLER                  PIC X(9)    VALUE '  STATUS '.
           05  VH-STATUS               PIC X(9).

       01  SUM-LINE-1.
           05  FILLER                  PIC X(4)    VALUE SPACES.
           05  FILLER                  PIC X(14)   VALUE 'GROSS SALES'.
           05  S1-GROSS                PIC ZZZ,ZZ9.99.
           05  FILLER                  PIC X(4)    VALUE SPACES.
           05  FILLER                  PIC X(10)   VALUE 'REFUNDS'.
           05  S1-REFUNDS              PIC ZZZ,ZZ9.99.
           05  FILLER                  PIC X(4)    VALUE SPACES.
           05  FILLER                  PIC X(12)   VALUE 'CHARGEBACKS'.
           05  S1-CHGBK                PIC ZZ,ZZ9.99.
           05  FILLER                  PIC X(2)    VALUE ' ('.
           05  S1-CB-COUNT             PIC Z9.
           05  FILLER                  PIC X       VALUE ')'.

       01  SUM-LINE-2.
           05  FILLER                  PIC X(4)    VALUE SPACES.
           05  FILLER                  PIC X(14)   VALUE 'NET SALES'.
           05  S2-NET                  PIC ZZZ,ZZ9.99-.
           05  FILLER                  PIC X(3)    VALUE SPACES.
           05  FILLER                  PIC X(10)   VALUE 'FEES'.
           05  S2-FEES                 PIC ZZ,ZZ9.99-.
           05  FILLER                  PIC X(4)    VALUE SPACES.
           05  FILLER                  PIC X(12)   VALUE 'TICKET TAX'.
           05  S2-TAX                  PIC ZZ,ZZ9.99-.

       01  SUM-LINE-3.
           05  FILLER                  PIC X(4)    VALUE SPACES.
           05  FILLER                  PIC X(14)   VALUE 'HOLDBACK'.
           05  S3-HOLD                 PIC ZZ,ZZ9.99.
           05  FILLER                  PIC X(5)    VALUE SPACES.
           05  FILLER                  PIC X(10)   VALUE 'RELEASED'.
           05  S3-RELEASE              PIC ZZZ,ZZ9.99 BLANK WHEN ZERO.
           05  FILLER                  PIC X(4)    VALUE SPACES.
           05  FILLER                  PIC X(12)   VALUE 'CARRIED IN'.
           05  S3-CARRY-IN             PIC ZZZ,ZZ9.99CR.

       01  BANK-LINE.
           05  FILLER                  PIC X(18)
                                       VALUE '    ACH RETURNS'.
           05  BL-PRINCIPAL            PIC ZZZ,ZZ9.99CR.
           05  FILLER                  PIC X(13) VALUE '  BANK FEE'.
           05  BL-FEE                  PIC ZZZ,ZZ9.99-.
           05  FILLER                  PIC X(16) VALUE '   ADJUSTMENT'.
           05  BL-ADJUST               PIC ZZZ,ZZ9.99CR.

       01  SUM-LINE-4.
           05  FILLER                  PIC X(4)    VALUE SPACES.
           05  FILLER                  PIC X(14)   VALUE 'PAYABLE'.
           05  S4-PAYABLE              PIC $$$$,$$9.99CR.
           05  FILLER                  PIC X(3)    VALUE SPACES.
           05  S4-DISPOSITION          PIC X(60).

       01  IDLE-LINE.
           05  FILLER                  PIC X(4)    VALUE SPACES.
           05  FILLER                  PIC X(12)   VALUE 'CARRIED IN'.
           05  IL-CARRY-IN             PIC ZZZ,ZZ9.99CR.
           05  FILLER                  PIC X(4)    VALUE SPACES.
           05  FILLER                  PIC X(10)   VALUE 'RELEASED'.
           05  IL-RELEASE              PIC ZZZ,ZZ9.99 BLANK WHEN ZERO.
           05  FILLER                  PIC X(4)    VALUE SPACES.
           05  FILLER                  PIC X(9)    VALUE 'PAYABLE'.
           05  IL-PAYABLE              PIC $$$$,$$9.99CR.

       01  IDLE-LINE-2.
           05  FILLER                  PIC X(4)    VALUE SPACES.
           05  IL-DISPOSITION          PIC X(60).

       01  REG-TOT-LINE.
           05  FILLER                  PIC X(2)    VALUE SPACES.
           05  FILLER                  PIC X(7)    VALUE 'REGION '.
           05  RT-REGION               PIC X(3).
           05  FILLER                  PIC X(8)    VALUE ' TOTALS '.
           05  FILLER                  PIC X(7)    VALUE 'VENUES '.
           05  RT-VENUES               PIC ZZ9.
           05  FILLER                  PIC X(12)   VALUE '  NET SALES '.
           05  RT-NET                  PIC Z,ZZZ,ZZ9.99-.
           05  FILLER                  PIC X(7)    VALUE '  FEES '.
           05  RT-FEES                 PIC ZZZ,ZZ9.99-.
           05  FILLER                  PIC X(6)    VALUE '  TAX '.
           05  RT-TAX                  PIC ZZZ,ZZ9.99-.
           05  FILLER                  PIC X(7)    VALUE '  PAID '.
           05  RT-PAID                 PIC $$,$$$,$$9.99.

       01  SUM-PAGE-LINE.
           05  FILLER                  PIC X(4)    VALUE SPACES.
           05  SM-LABEL                PIC X(30).
           05  SM-VALUE                PIC X(16).
           05  FILLER                  PIC X(2)    VALUE SPACES.
           05  SM-VALUE-2              PIC X(16).

       01  EXC-HDG.
           05  FILLER                  PIC X(37)
               VALUE 'SETTLEMENT EXCEPTIONS  BUSINESS DATE '.
           05  EH-DATE                 PIC 9(8).

       01  EXC-LINE.
           05  EL-CODE                 PIC X(3).
           05  FILLER                  PIC X       VALUE SPACE.
           05  EL-ID                   PIC X(10).
           05  FILLER                  PIC X       VALUE SPACE.
           05  EL-VENUE                PIC X(5).
           05  FILLER                  PIC X       VALUE SPACE.
           05  EL-TEXT                 PIC X(32).
           05  FILLER                  PIC X       VALUE SPACE.
           05  EL-AMOUNT               PIC X(14).

       01  EXC-TRAILER.
           05  FILLER                  PIC X(11)   VALUE 'EXCEPTIONS '.
           05  ET-TOTAL                PIC ZZZ9.
           05  FILLER                  PIC X(9)    VALUE '  ERRORS '.
           05  ET-ERRORS               PIC ZZZ9.
           05  FILLER                  PIC X(11)   VALUE '  WARNINGS '.
           05  ET-WARNINGS             PIC ZZZ9.
