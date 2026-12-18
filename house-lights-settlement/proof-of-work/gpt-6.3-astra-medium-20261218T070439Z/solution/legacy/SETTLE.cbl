       IDENTIFICATION DIVISION.
       PROGRAM-ID. SETTLE.

       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT CONTROL-FILE     ASSIGN TO CTLFILE
                  ORGANIZATION IS LINE SEQUENTIAL
                  FILE STATUS IS WS-FS-CTL.
           SELECT VENUE-FILE       ASSIGN TO VENUES
                  ORGANIZATION IS LINE SEQUENTIAL
                  FILE STATUS IS WS-FS-VEN.
           SELECT FEE-FILE         ASSIGN TO FEEPLAN
                  ORGANIZATION IS LINE SEQUENTIAL
                  FILE STATUS IS WS-FS-FEE.
           SELECT TAX-FILE         ASSIGN TO TAXRATE
                  ORGANIZATION IS LINE SEQUENTIAL
                  FILE STATUS IS WS-FS-TAX.
           SELECT CARRY-IN-FILE    ASSIGN TO CARRYIN
                  ORGANIZATION IS LINE SEQUENTIAL
                  FILE STATUS IS WS-FS-CIN.
           SELECT ADVICE-FILE      ASSIGN TO ADVICE
                  ORGANIZATION IS LINE SEQUENTIAL.
           SELECT RETURN-FILE      ASSIGN TO RETURNS
                  ORGANIZATION IS SEQUENTIAL.
           SELECT ADJ-FILE         ASSIGN TO ADJUST
                  ORGANIZATION IS SEQUENTIAL.
           SELECT ADJ-WORK-FILE    ASSIGN TO ADJWORK
                  ORGANIZATION IS SEQUENTIAL.
           SELECT ADJ-SORT-FILE    ASSIGN TO SORTWK3.
           SELECT TRANS-FILE       ASSIGN TO TRANS
                  ORGANIZATION IS LINE SEQUENTIAL.
           SELECT ID-WORK-FILE     ASSIGN TO IDWORK
                  ORGANIZATION IS LINE SEQUENTIAL.
           SELECT ID-SORT-FILE     ASSIGN TO SORTWK1.
           SELECT SETTLE-SORT-FILE ASSIGN TO SORTWK2.
           SELECT STMT-FILE        ASSIGN TO STMTRPT
                  ORGANIZATION IS LINE SEQUENTIAL.
           SELECT ACH-FILE         ASSIGN TO PAYOUT
                  ORGANIZATION IS SEQUENTIAL.
           SELECT GL-FILE          ASSIGN TO GLINTF
                  ORGANIZATION IS LINE SEQUENTIAL.
           SELECT CARRY-OUT-FILE   ASSIGN TO CARRYOUT
                  ORGANIZATION IS LINE SEQUENTIAL.
           SELECT EXCP-FILE        ASSIGN TO EXCPRPT
                  ORGANIZATION IS LINE SEQUENTIAL.

       DATA DIVISION.
       FILE SECTION.
       FD  CONTROL-FILE.
           COPY CTLREC.
       FD  VENUE-FILE.
           COPY VENREC.
       FD  FEE-FILE.
           COPY FEEREC.
       FD  TAX-FILE.
           COPY TAXREC.
       FD  CARRY-IN-FILE.
           COPY CRYREC.
       FD  ADVICE-FILE.
           COPY ADVREC.
       FD  RETURN-FILE.
           COPY RTNREC.
       FD  ADJ-FILE.
       01  ADJ-INPUT                   PIC X(36).
       FD  ADJ-WORK-FILE.
           COPY ADJREC.
       SD  ADJ-SORT-FILE.
       01  AS-REC.
           05  AS-ID                   PIC X(10).
           05  FILLER                  PIC X(26).
       FD  TRANS-FILE.
       01  TRANS-FILE-REC              PIC X(50).
       FD  ID-WORK-FILE.
           COPY TRNREC.
       SD  ID-SORT-FILE.
       01  IDS-REC.
           05  IDS-ID                  PIC X(10).
           05  FILLER                  PIC X(40).
       SD  SETTLE-SORT-FILE.
       01  SS-REC.
           05  SS-REGION               PIC X(3).
           05  SS-VENUE                PIC X(5).
           05  SS-SHOW-DATE            PIC 9(8).
           05  SS-SHOW-TIME            PIC 9(4).
           05  SS-ID                   PIC X(10).
           05  SS-TYPE                 PIC X.
           05  SS-QTY                  PIC 9(3).
           05  SS-AMOUNT               PIC S9(7)V99
                                       SIGN LEADING SEPARATE.
           05  SS-CHANNEL              PIC X(2).
           05  SS-VX                   PIC 9(4).
       FD  STMT-FILE.
       01  STMT-LINE                   PIC X(132).
       FD  ACH-FILE.
       01  ACH-REC                     PIC X(94).
       FD  GL-FILE.
           COPY GLREC.
       FD  CARRY-OUT-FILE.
           COPY CRYREC REPLACING LEADING ==CI-== BY ==CO-==.
       FD  EXCP-FILE.
       01  EXCP-LINE                   PIC X(100).

       WORKING-STORAGE SECTION.
       01  WS-REVISION-WORK.
           05  WS-ADJ-EOF              PIC X       VALUE 'N'.
               88  END-OF-ADJUSTMENTS              VALUE 'Y'.
           05  WS-VOID-SW              PIC X       VALUE 'N'.
               88  TICKET-VOID                     VALUE 'Y'.
           05  WS-CUTOFF               PIC 9(4).
           05  WS-REVISION             PIC 9(3).
           05  WS-CURRENT-VX           PIC 9(4).
           05  WS-REVISED-QTY          PIC S9(4).
           05  WS-REVISED-AMT          PIC S9(8)V99.
           05  WS-WITHDRAWALS          PIC 9(7)    VALUE ZERO.

       01  WS-FILE-STATUS.
           05  WS-FS-CTL               PIC XX.
           05  WS-FS-VEN               PIC XX.
           05  WS-FS-FEE               PIC XX.
           05  WS-FS-TAX               PIC XX.
           05  WS-FS-CIN               PIC XX.

       01  WS-SWITCHES.
           05  WS-EOF-SW               PIC X       VALUE 'N'.
               88  END-OF-FILE                     VALUE 'Y'.
           05  WS-SORT-EOF-SW          PIC X       VALUE 'N'.
               88  END-OF-SORT                     VALUE 'Y'.
           05  WS-FIRST-SW             PIC X       VALUE 'Y'.
               88  FIRST-RECORD                    VALUE 'Y'.
           05  WS-MONTH-END-SW         PIC X       VALUE 'N'.
               88  MONTH-END                       VALUE 'Y'.
           05  WS-RATE-SW              PIC X       VALUE 'N'.
               88  RATE-FOUND                      VALUE 'Y'.
           05  WS-IDLE-HDR-SW          PIC X       VALUE 'N'.
           05  WS-HOLIDAY-SW           PIC X       VALUE 'N'.
               88  BANK-HOLIDAY                    VALUE 'Y'.

       01  WS-DATE-WORK.
           05  WS-BUS-DATE             PIC 9(8).
           05  FILLER REDEFINES WS-BUS-DATE.
               10  WS-BUS-CCYY         PIC 9(4).
               10  WS-BUS-MM           PIC 99.
               10  WS-BUS-DD           PIC 99.
           05  WS-BUS-INT              PIC 9(7).
           05  WS-WORK-INT             PIC 9(7).
           05  WS-WORK-DATE            PIC 9(8).
           05  FILLER REDEFINES WS-WORK-DATE.
               10  WS-WORK-CCYY        PIC 9(4).
               10  WS-WORK-MM          PIC 99.
               10  WS-WORK-DD          PIC 99.
           05  WS-EFF-DATE             PIC 9(8).
           05  WS-DAY-OF-WEEK          PIC 9.
           05  WS-TAX-DATE             PIC 9(8).
           05  FILLER REDEFINES WS-TAX-DATE.
               10  WS-TAX-CC           PIC 99.
               10  WS-TAX-YYMMDD       PIC 9(6).
           05  WS-MDY                  PIC 9(8).
           05  FILLER REDEFINES WS-MDY.
               10  WS-MDY-MM           PIC 99.
               10  WS-MDY-DD           PIC 99.
               10  WS-MDY-CCYY         PIC 9(4).
           05  WS-MDY6                 PIC 9(6).
           05  FILLER REDEFINES WS-MDY6.
               10  WS-MDY6-MM          PIC 99.
               10  WS-MDY6-DD          PIC 99.
               10  WS-MDY6-YY          PIC 99.

       01  WS-HOLIDAY-VALUES.
           05  FILLER                  PIC 9(8)    VALUE 20261126.
           05  FILLER                  PIC 9(8)    VALUE 20261225.
           05  FILLER                  PIC 9(8)    VALUE 20270101.
           05  FILLER                  PIC 9(8)    VALUE 20270118.
           05  FILLER                  PIC 9(8)    VALUE 20270215.
           05  FILLER                  PIC 9(8)    VALUE 20270531.
           05  FILLER                  PIC 9(8)    VALUE 20270705.
           05  FILLER                  PIC 9(8)    VALUE 20270906.
           05  FILLER                  PIC 9(8)    VALUE 20271011.
           05  FILLER                  PIC 9(8)    VALUE 20271111.
           05  FILLER                  PIC 9(8)    VALUE 20271125.
           05  FILLER                  PIC 9(8)    VALUE 20271224.
       01  WS-HOLIDAY-TABLE REDEFINES WS-HOLIDAY-VALUES.
           05  WS-HOLIDAY              PIC 9(8)    OCCURS 12 TIMES
                                       INDEXED BY HX.

       01  WS-REGION-VALUES.
           05  FILLER  PIC X(23)  VALUE 'NE NORTHEAST'.
           05  FILLER  PIC X(23)  VALUE 'MA MID-ATLANTIC'.
           05  FILLER  PIC X(23)  VALUE 'SE SOUTHEAST'.
           05  FILLER  PIC X(23)  VALUE 'MW MIDWEST'.
           05  FILLER  PIC X(23)  VALUE 'SW SOUTHWEST'.
           05  FILLER  PIC X(23)  VALUE 'PC PACIFIC'.
       01  WS-REGION-TABLE REDEFINES WS-REGION-VALUES.
           05  WS-REGION-ENTRY         OCCURS 6 TIMES INDEXED BY RX.
               10  WS-REGION-CODE      PIC X(3).
               10  WS-REGION-NAME      PIC X(20).

       01  WS-VENUE-TABLE.
           05  WS-VEN-COUNT            PIC 9(4)    VALUE ZERO.
           05  WS-VEN-ENTRY            OCCURS 1 TO 500 TIMES
                                       DEPENDING ON WS-VEN-COUNT
                                       ASCENDING KEY IS VT-ID
                                       INDEXED BY VX.
               10  VT-ID               PIC X(5).
               10  VT-NAME             PIC X(30).
               10  VT-REGION           PIC X(3).
               10  VT-PLAN             PIC X(4).
               10  VT-JURIS            PIC X(4).
               10  VT-STATUS           PIC X.
                   88  VT-ACTIVE                   VALUE 'A'.
                   88  VT-SUSPENDED                VALUE 'S'.
                   88  VT-CLOSED                   VALUE 'C'.
               10  VT-HOLD-PCT         PIC V999.
               10  VT-MIN-PAYOUT       PIC 9(4)V99.
               10  VT-PAY-METHOD       PIC X.
               10  VT-ROUTING          PIC 9(9).
               10  VT-ACCOUNT          PIC X(17).
               10  VT-ACCT-TYPE        PIC X.
               10  VT-HAS-CARRY        PIC X.
               10  VT-CARRY-BAL        PIC S9(9)V99.
               10  VT-CARRY-HOLD       PIC 9(9)V99.
               10  VT-CARRY-DATE       PIC 9(8).
               10  VT-ADV-LINES        PIC 9.
               10  VT-ADV-COUNT        PIC 9(5).
               10  VT-ADVANCE          PIC S9(9)V99.
               10  VT-RETURN-LINES     PIC 9.
               10  VT-RETURN-AMT       PIC S9(9)V99.
               10  VT-BANK-FEE         PIC S9(9)V99.
               10  VT-ACTIVITY         PIC X.
               10  VT-CARRY-ACTION     PIC X.
               10  VT-NEW-BAL          PIC S9(9)V99.
               10  VT-NEW-HOLD         PIC 9(9)V99.

       01  WS-FEE-TABLE.
           05  WS-FEE-COUNT            PIC 9(3)    VALUE ZERO.
           05  WS-FEE-ENTRY            OCCURS 1 TO 50 TIMES
                                       DEPENDING ON WS-FEE-COUNT
                                       ASCENDING KEY IS FT-CODE
                                       INDEXED BY FX.
               10  FT-CODE             PIC X(4).
               10  FT-PER-TICKET       PIC 9V99.
               10  FT-TIER-COUNT       PIC 9.
               10  FT-TIER             OCCURS 3 TIMES.
                   15  FT-TIER-LIMIT   PIC 9(7)V99.
                   15  FT-TIER-PCT     PIC V9(4).
               10  FT-CAP              PIC 9(5)V99.
               10  FT-FLOOR            PIC 9(3)V99.
               10  FT-REFUND-PCT       PIC V9(4).
               10  FT-CB-FEE           PIC 9(2)V99.

       01  WS-TAX-TABLE.
           05  WS-TAX-COUNT            PIC 9(3)    VALUE ZERO.
           05  WS-TAX-ENTRY            OCCURS 200 TIMES INDEXED BY TX.
               10  TT-JURIS            PIC X(4).
               10  TT-EFF-DATE         PIC 9(8).
               10  TT-RATE             PIC V9(5).

       01  WS-CURRENT.
           05  WS-CUR-REGION           PIC X(3).
           05  WS-CUR-VENUE            PIC X(5).
           05  WS-CUR-VX               PIC 9(4).
           05  WS-CUR-JURIS            PIC X(4).
           05  WS-CUR-SHOW-DATE        PIC 9(8).
           05  WS-CUR-SHOW-TIME        PIC 9(4).
           05  FILLER REDEFINES WS-CUR-SHOW-TIME.
               10  WS-CUR-SHOW-HH      PIC 99.
               10  WS-CUR-SHOW-MI      PIC 99.
           05  WS-PREV-ID              PIC X(10).
           05  WS-PREV-KEY             PIC X(10).
           05  WS-VX-NUM               PIC 9(4).
           05  WS-TIER                 PIC 9.
           05  WS-T                    PIC 9.
           05  WS-BEST-EFF             PIC 9(8).
           05  WS-TAX-RATE             PIC V9(5).

       01  WS-SHOW-TOTALS.
           05  WS-SH-SOLD              PIC 9(5).
           05  WS-SH-COMP              PIC 9(5).
           05  WS-SH-REF-QTY           PIC 9(5).
           05  WS-SH-ISSUED            PIC 9(5).
           05  WS-SH-KIOSK-TXNS        PIC 9(5).
           05  WS-SH-CB-COUNT          PIC 9(3).
           05  WS-SH-GROSS             PIC S9(9)V99.
           05  WS-SH-REFUNDS           PIC S9(9)V99.
           05  WS-SH-CHGBK             PIC S9(9)V99.
           05  WS-SH-EXCH              PIC S9(9)V99.
           05  WS-SH-NET               PIC S9(9)V99.
           05  WS-SH-TAX               PIC S9(7)V99.

       01  WS-VENUE-TOTALS.
           05  WS-V-SOLD               PIC 9(7).
           05  WS-V-CB-COUNT           PIC 9(5).
           05  WS-V-GROSS              PIC S9(9)V99.
           05  WS-V-REFUNDS            PIC S9(9)V99.
           05  WS-V-CHGBK              PIC S9(9)V99.
           05  WS-V-EXCH               PIC S9(9)V99.
           05  WS-V-NET                PIC S9(9)V99.
           05  WS-V-TAX                PIC S9(9)V99.
           05  WS-V-FEE                PIC S9(9)V99.
           05  WS-V-PCT-FEE            PIC S9(9)V99.
           05  WS-V-REF-FEE            PIC S9(9)V99.
           05  WS-V-CB-FEES            PIC S9(9)V99.
           05  WS-V-HOLD               PIC 9(9)V99.
           05  WS-V-HOLD-BAL           PIC 9(9)V99.
           05  WS-V-RELEASE            PIC 9(9)V99.
           05  WS-V-CARRY-IN           PIC S9(9)V99.
           05  WS-V-PAYABLE            PIC S9(9)V99.
           05  WS-V-PAID               PIC S9(9)V99.
           05  WS-V-CARRY-OUT          PIC S9(9)V99.
           05  WS-V-WRITE-OFF          PIC S9(9)V99.
           05  WS-DISPOSITION          PIC X(60).

       01  WS-REGION-TOTALS.
           05  WS-R-VENUES             PIC 9(4).
           05  WS-R-NET                PIC S9(11)V99.
           05  WS-R-FEES               PIC S9(11)V99.
           05  WS-R-TAX                PIC S9(11)V99.
           05  WS-R-PAID               PIC S9(11)V99.

       01  WS-GRAND-TOTALS.
           05  WS-G-READ               PIC 9(7)    VALUE ZERO.
           05  WS-G-SETTLED            PIC 9(7)    VALUE ZERO.
           05  WS-G-REJECTED           PIC 9(7)    VALUE ZERO.
           05  WS-G-KIOSK              PIC 9(7)    VALUE ZERO.
           05  WS-G-VENUES             PIC 9(5)    VALUE ZERO.
           05  WS-G-NET                PIC S9(11)V99 VALUE ZERO.
           05  WS-G-FEES               PIC S9(11)V99 VALUE ZERO.
           05  WS-G-TAX                PIC S9(11)V99 VALUE ZERO.
           05  WS-G-HOLD               PIC S9(11)V99 VALUE ZERO.
           05  WS-G-RELEASE            PIC S9(11)V99 VALUE ZERO.
           05  WS-G-ACH-COUNT          PIC 9(5)    VALUE ZERO.
           05  WS-G-ACH-TOTAL          PIC S9(11)V99 VALUE ZERO.
           05  WS-G-CHK-COUNT          PIC 9(5)    VALUE ZERO.
           05  WS-G-CHK-TOTAL          PIC S9(11)V99 VALUE ZERO.
           05  WS-G-CARRIED            PIC S9(11)V99 VALUE ZERO.
           05  WS-G-WRITTEN-OFF        PIC S9(11)V99 VALUE ZERO.
           05  WS-G-ERRORS             PIC 9(5)    VALUE ZERO.
           05  WS-G-WARNINGS           PIC 9(5)    VALUE ZERO.

       01  WS-ACH-WORK.
           05  WS-ACH-ODFI             PIC 9(8)    VALUE 99900000.
           05  WS-TRACE-SEQ            PIC 9(7).
           05  WS-TRACE-NO.
               10  WS-TRACE-ODFI       PIC 9(8).
               10  WS-TRACE-SEQ-OUT    PIC 9(7).
           05  WS-ENTRY-HASH           PIC 9(12)   VALUE ZERO.
           05  WS-ENTRY-COUNT          PIC 9(6)    VALUE ZERO.
           05  WS-ACH-CREDIT-TOTAL     PIC 9(12)   VALUE ZERO.
           05  WS-ACH-RECORDS          PIC 9(6)    VALUE ZERO.
           05  WS-ACH-BLOCKS           PIC 9(6).
           05  WS-ACH-REM              PIC 9(2).
           05  WS-ACH-FILL             PIC 9(2).
           05  WS-ROUTING              PIC 9(9).
           05  FILLER REDEFINES WS-ROUTING.
               10  WS-RDFI-ID          PIC 9(8).
               10  WS-RDFI-CHECK       PIC 9.
           05  FILLER REDEFINES WS-ROUTING.
               10  WS-RD               PIC 9       OCCURS 9 TIMES.
           05  WS-ABA-SUM              PIC 9(4).

           COPY ADVFMT.
       01  WS-ADVANCES.
           05  AT-BANK                 OCCURS 4 INDEXED BY ABX.
               10  AT-SLOT             OCCURS 99 INDEXED BY ASX.
                   15  AT-VENUE        PIC X(5).
                   15  AT-LAST         PIC 999.
                   15  AT-PRINCIPAL    PIC S9(7)V99.
       01  ADVANCE-LINE.
           05  FILLER                  PIC X(24)
                                       VALUE '    MERCHANT ADVANCES'.
           05  AL-AMOUNT               PIC ZZ,ZZZ,ZZ9.99-.
           05  FILLER                  PIC X(15) VALUE '    ACCEPTED'.
           05  AL-COUNT                PIC ZZZZ9.

       01  WS-SUSPENSE.
           05  WS-BANK                 OCCURS 4 INDEXED BY BX.
               10  BT-RESIDUE          PIC SV9(7) COMP-3.
               10  BT-RETURN           OCCURS 99 INDEXED BY SX.
                   15  BT-VENUE        PIC X(5).
                   15  BT-TRACE        PIC X(10).
                   15  BT-LAST         PIC 9(3) COMP-3.
                   15  BT-OPEN         PIC 9(10)V99 COMP-3.
                   15  BT-RATE         PIC V9(5) COMP-3.
       01  WS-RETURN-WORK.
           05  WS-RT-APPLY             PIC S9(7)V99 COMP-3.
           05  WS-RT-ACCRUAL           PIC S9(8)V9(7) COMP-3.
           05  WS-RT-FEE               PIC S9(8)V99 COMP-3.
           05  WS-RT-QUOTED            PIC S9(8)V99 COMP-3.
           05  WS-RT-DIFFERENCE        PIC S9(8)V99 COMP-3.

       01  WS-GL-WORK.
           05  WS-GL-ACCT              PIC X(6).
           05  WS-GL-DESC              PIC X(24).
           05  WS-GL-AMT               PIC S9(9)V99.
           05  WS-GL-COUNT             PIC 9(6)    VALUE ZERO.
           05  WS-GL-DEBITS            PIC 9(11)V99 VALUE ZERO.
           05  WS-GL-CREDITS           PIC 9(11)V99 VALUE ZERO.

       01  WS-EXCEPTION-WORK.
           05  WS-EXC-CODE             PIC X(3).
           05  WS-EXC-ID               PIC X(10)   VALUE SPACES.
           05  WS-EXC-VENUE            PIC X(5)    VALUE SPACES.
           05  WS-EXC-TEXT             PIC X(32).
           05  WS-EXC-AMT              PIC X(14)   VALUE SPACES.

       01  WS-PRINT-CONTROL.
           05  WS-PAGE-NO              PIC 9(4)    VALUE ZERO.
           05  WS-LINE-CTR             PIC 99      VALUE ZERO.
           05  WS-BODY-LIMIT           PIC 99      VALUE 56.
           05  WS-CHECK-NO             PIC 9(6).

       01  WS-EDIT-FIELDS.
           05  WS-ED-AMT-U             PIC ZZZ,ZZ9.99.
           05  WS-ED-AMT-S             PIC ZZZ,ZZ9.99-.
           05  WS-ED-CHECK             PIC ***,**9.99.
           05  WS-ED-COUNT             PIC ZZZ,ZZ9.
           05  WS-ED-BIG-S             PIC ZZ,ZZZ,ZZ9.99-.
           05  WS-ED-BIG-U             PIC ZZ,ZZZ,ZZ9.99.
           05  WS-ED-BIG-D             PIC $$$,$$$,$$9.99.
           05  WS-ED-DATE              PIC 99/99/9999.

           COPY ACHREC.
           COPY RPTLINES.

       01  WS-CURRENCY.
           05  FX-WINDOW               OCCURS 99 INDEXED BY DX.
               10  FX-FRACTION         PIC S9V9(6) VALUE ZERO.
           05  FX-LOCAL                PIC S9(9)V9(6).
           05  FX-TENDER               PIC S9(9)V99.
           05  FX-BOOKED               PIC S9(9)V99.

       PROCEDURE DIVISION.
       0000-MAIN.
           PERFORM 1000-INITIALIZE THRU 1000-EXIT
           SORT ID-SORT-FILE
               ON ASCENDING KEY IDS-ID
               WITH DUPLICATES IN ORDER
               USING TRANS-FILE
               GIVING ID-WORK-FILE
           SORT ADJ-SORT-FILE
               ON ASCENDING KEY AS-ID
               WITH DUPLICATES IN ORDER
               USING ADJ-FILE
               GIVING ADJ-WORK-FILE
           SORT SETTLE-SORT-FILE
               ON ASCENDING KEY SS-REGION SS-VENUE
                                SS-SHOW-DATE SS-SHOW-TIME
               WITH DUPLICATES IN ORDER
               INPUT PROCEDURE IS 2000-VALIDATE THRU 2000-EXIT
               OUTPUT PROCEDURE IS 3000-SETTLE THRU 3000-EXIT
           PERFORM 5000-IDLE-VENUES THRU 5000-EXIT
           PERFORM 6000-SUMMARY-PAGE THRU 6000-EXIT
           PERFORM 7000-CARRY-OUT THRU 7000-EXIT
           PERFORM 8000-CLOSE-ACH THRU 8000-EXIT
           PERFORM 9000-TERMINATE THRU 9000-EXIT
           STOP RUN.

       1000-INITIALIZE.
           OPEN INPUT CONTROL-FILE
           IF WS-FS-CTL NOT = '00'
               DISPLAY 'SETTLE: CANNOT OPEN CTLFILE ' WS-FS-CTL
               MOVE 16 TO RETURN-CODE
               STOP RUN.
           READ CONTROL-FILE
               AT END
                   DISPLAY 'SETTLE: CONTROL CARD MISSING'
                   MOVE 16 TO RETURN-CODE
                   STOP RUN.
           MOVE CTL-RUN-TIME TO WS-CUTOFF.
           CLOSE CONTROL-FILE.
           MOVE CTL-BUS-DATE TO WS-BUS-DATE.
           IF FUNCTION TEST-DATE-YYYYMMDD (WS-BUS-DATE) NOT = ZERO
               DISPLAY 'SETTLE: BAD BUSINESS DATE ' CTL-BUS-DATE
               MOVE 16 TO RETURN-CODE
               STOP RUN.
           MOVE CTL-FIRST-TRACE TO WS-TRACE-SEQ.
           MOVE CTL-FIRST-CHECK TO WS-CHECK-NO.
           MOVE WS-BUS-MM TO WS-MDY-MM.
           MOVE WS-BUS-DD TO WS-MDY-DD.
           MOVE WS-BUS-CCYY TO WS-MDY-CCYY.
           MOVE WS-MDY TO HDG-2-DATE.
           MOVE CTL-RUN-NO TO HDG-2-RUN.
           PERFORM 1100-DATES THRU 1100-EXIT.
           OPEN OUTPUT STMT-FILE ACH-FILE GL-FILE
                       CARRY-OUT-FILE EXCP-FILE.
           MOVE WS-BUS-DATE TO EH-DATE.
           WRITE EXCP-LINE FROM EXC-HDG.
           PERFORM 1200-LOAD-VENUES THRU 1200-EXIT.
           PERFORM 1300-LOAD-FEES THRU 1300-EXIT.
           PERFORM 1400-LOAD-TAXES THRU 1400-EXIT.
           PERFORM 1500-LOAD-CARRY THRU 1500-EXIT.
           PERFORM 1550-LOAD-RETURNS.
           PERFORM 1591-LOAD-ADVICE.
           PERFORM 1600-OPEN-ACH THRU 1600-EXIT.
       1000-EXIT.
           EXIT.

       1100-DATES.
           COMPUTE WS-BUS-INT = FUNCTION INTEGER-OF-DATE (WS-BUS-DATE)
           COMPUTE WS-WORK-INT = WS-BUS-INT + 1
           COMPUTE WS-WORK-DATE =
                   FUNCTION DATE-OF-INTEGER (WS-WORK-INT)
           IF WS-WORK-MM NOT = WS-BUS-MM
               SET MONTH-END TO TRUE.
           MOVE WS-BUS-INT TO WS-WORK-INT.
       1110-NEXT-DAY.
           ADD 1 TO WS-WORK-INT.
           COMPUTE WS-WORK-DATE =
                   FUNCTION DATE-OF-INTEGER (WS-WORK-INT).
           COMPUTE WS-DAY-OF-WEEK = FUNCTION MOD (WS-WORK-INT, 7).
           IF WS-DAY-OF-WEEK = 6 OR 0
               GO TO 1110-NEXT-DAY.
           MOVE 'N' TO WS-HOLIDAY-SW.
           PERFORM VARYING HX FROM 1 BY 1 UNTIL HX > 12
               IF WS-HOLIDAY (HX) = WS-WORK-DATE
                   SET BANK-HOLIDAY TO TRUE
               END-IF
           END-PERFORM.
           IF BANK-HOLIDAY
               GO TO 1110-NEXT-DAY.
           MOVE WS-WORK-DATE TO WS-EFF-DATE.
       1100-EXIT.
           EXIT.

       1200-LOAD-VENUES.
           OPEN INPUT VENUE-FILE.
           IF WS-FS-VEN NOT = '00'
               DISPLAY 'SETTLE: CANNOT OPEN VENUES ' WS-FS-VEN
               MOVE 16 TO RETURN-CODE
               STOP RUN.
           MOVE 'N' TO WS-EOF-SW.
           MOVE LOW-VALUES TO WS-PREV-KEY.
           PERFORM UNTIL END-OF-FILE
               READ VENUE-FILE
                   AT END
                       SET END-OF-FILE TO TRUE
                   NOT AT END
                       IF VEN-ID NOT > WS-PREV-KEY
                           DISPLAY 'SETTLE: VENUES OUT OF SEQUENCE '
                                   VEN-ID
                           MOVE 16 TO RETURN-CODE
                           STOP RUN
                       END-IF
                       MOVE VEN-ID TO WS-PREV-KEY
                       ADD 1 TO WS-VEN-COUNT
                       SET VX TO WS-VEN-COUNT
                       MOVE VEN-ID TO VT-ID (VX)
                       MOVE VEN-NAME TO VT-NAME (VX)
                       MOVE VEN-REGION TO VT-REGION (VX)
                       MOVE VEN-PLAN TO VT-PLAN (VX)
                       MOVE VEN-JURIS TO VT-JURIS (VX)
                       MOVE VEN-STATUS TO VT-STATUS (VX)
                       MOVE VEN-HOLD-PCT TO VT-HOLD-PCT (VX)
                       MOVE VEN-MIN-PAYOUT TO VT-MIN-PAYOUT (VX)
                       MOVE VEN-PAY-METHOD TO VT-PAY-METHOD (VX)
                       MOVE VEN-ROUTING TO VT-ROUTING (VX)
                       MOVE VEN-ACCOUNT TO VT-ACCOUNT (VX)
                       MOVE VEN-ACCT-TYPE TO VT-ACCT-TYPE (VX)
                       MOVE 'N' TO VT-HAS-CARRY (VX)
                       MOVE 'N' TO VT-ACTIVITY (VX)
                       MOVE SPACE TO VT-CARRY-ACTION (VX)
                       MOVE ZERO TO VT-CARRY-BAL (VX)
                                    VT-CARRY-HOLD (VX)
                                    VT-CARRY-DATE (VX)
                                    VT-ADV-LINES (VX)
                                    VT-ADV-COUNT (VX)
                                    VT-ADVANCE (VX)
                                    VT-RETURN-LINES (VX)
                                    VT-RETURN-AMT (VX)
                                    VT-BANK-FEE (VX)
                                    VT-NEW-BAL (VX)
                                    VT-NEW-HOLD (VX)
               END-READ
           END-PERFORM.
           CLOSE VENUE-FILE.
       1200-EXIT.
           EXIT.

       1300-LOAD-FEES.
           OPEN INPUT FEE-FILE.
           IF WS-FS-FEE NOT = '00'
               DISPLAY 'SETTLE: CANNOT OPEN FEEPLAN ' WS-FS-FEE
               MOVE 16 TO RETURN-CODE
               STOP RUN.
           MOVE 'N' TO WS-EOF-SW.
           MOVE LOW-VALUES TO WS-PREV-KEY.
           PERFORM UNTIL END-OF-FILE
               READ FEE-FILE
                   AT END
                       SET END-OF-FILE TO TRUE
                   NOT AT END
                       IF FEE-CODE NOT > WS-PREV-KEY
                           DISPLAY 'SETTLE: FEEPLAN OUT OF SEQUENCE '
                                   FEE-CODE
                           MOVE 16 TO RETURN-CODE
                           STOP RUN
                       END-IF
                       MOVE FEE-CODE TO WS-PREV-KEY
                       ADD 1 TO WS-FEE-COUNT
                       SET FX TO WS-FEE-COUNT
                       MOVE FEE-REC TO WS-FEE-ENTRY (FX)
               END-READ
           END-PERFORM.
           CLOSE FEE-FILE.
       1300-EXIT.
           EXIT.

       1400-LOAD-TAXES.
           OPEN INPUT TAX-FILE.
           IF WS-FS-TAX NOT = '00'
               DISPLAY 'SETTLE: CANNOT OPEN TAXRATE ' WS-FS-TAX
               MOVE 16 TO RETURN-CODE
               STOP RUN.
           MOVE 'N' TO WS-EOF-SW.
           PERFORM UNTIL END-OF-FILE
               READ TAX-FILE
                   AT END
                       SET END-OF-FILE TO TRUE
                   NOT AT END
                       ADD 1 TO WS-TAX-COUNT
                       SET TX TO WS-TAX-COUNT
                       MOVE TAX-JURIS TO TT-JURIS (TX)
                       MOVE TAX-RATE TO TT-RATE (TX)
                       IF TAX-EFF-YY < 50
                           MOVE 20 TO WS-TAX-CC
                       ELSE
                           MOVE 19 TO WS-TAX-CC
                       END-IF
                       MOVE TAX-EFF-DATE TO WS-TAX-YYMMDD
                       MOVE WS-TAX-DATE TO TT-EFF-DATE (TX)
               END-READ
           END-PERFORM.
           CLOSE TAX-FILE.
       1400-EXIT.
           EXIT.

       1500-LOAD-CARRY.
           OPEN INPUT CARRY-IN-FILE.
           IF WS-FS-CIN NOT = '00'
               DISPLAY 'SETTLE: CANNOT OPEN CARRYIN ' WS-FS-CIN
               MOVE 16 TO RETURN-CODE
               STOP RUN.
           MOVE 'N' TO WS-EOF-SW.
           PERFORM UNTIL END-OF-FILE
               READ CARRY-IN-FILE
                   AT END
                       SET END-OF-FILE TO TRUE
                   NOT AT END
                       PERFORM 1510-ATTACH-CARRY
               END-READ
           END-PERFORM.
           CLOSE CARRY-IN-FILE.
       1500-EXIT.
           EXIT.

       1510-ATTACH-CARRY.
           SEARCH ALL WS-VEN-ENTRY
               AT END
                   MOVE 'W06' TO WS-EXC-CODE
                   MOVE 'CARRIED BALANCE - UNKNOWN VENUE'
                     TO WS-EXC-TEXT
                   MOVE CI-VENUE TO WS-EXC-VENUE
                   MOVE CI-BALANCE TO WS-ED-AMT-S
                   MOVE WS-ED-AMT-S TO WS-EXC-AMT
                   PERFORM 2950-WARN
               WHEN VT-ID (VX) = CI-VENUE
                   MOVE 'Y' TO VT-HAS-CARRY (VX)
                   MOVE CI-BALANCE TO VT-CARRY-BAL (VX)
                   MOVE CI-HOLDBACK TO VT-CARRY-HOLD (VX)
                   MOVE CI-LAST-DATE TO VT-CARRY-DATE (VX)
           END-SEARCH.

       1550-LOAD-RETURNS.
           INITIALIZE WS-SUSPENSE.
           OPEN INPUT RETURN-FILE.
           MOVE 'N' TO WS-EOF-SW.
           PERFORM UNTIL END-OF-FILE
               READ RETURN-FILE
                   AT END SET END-OF-FILE TO TRUE
                   NOT AT END PERFORM 1560-RECONCILE
               END-READ
           END-PERFORM.
           CLOSE RETURN-FILE.

       1560-RECONCILE.
           MOVE RT-PRINCIPAL TO WS-RT-APPLY WS-ED-AMT-S.
           SEARCH ALL WS-VEN-ENTRY
               AT END
                   MOVE 'W09' TO WS-EXC-CODE
                   MOVE 'ACH RETURN - UNKNOWN VENUE' TO WS-EXC-TEXT
                   PERFORM 1590-RETURN-WARNING
                   EXIT PARAGRAPH
               WHEN VT-ID (VX) = RT-VENUE
                   CONTINUE
           END-SEARCH.
           SET BX TO RT-BANK.
           SET SX TO RT-SLOT.
           EVALUATE TRUE
               WHEN RT-SEQUENCE <= BT-LAST (BX SX)
                   MOVE 'W10' TO WS-EXC-CODE
                   MOVE 'ACH RETURN - STALE SEQUENCE' TO WS-EXC-TEXT
               WHEN RT-PRINCIPAL = ZERO
                   MOVE 'W11' TO WS-EXC-CODE
                   MOVE 'ACH RETURN - ZERO PRINCIPAL' TO WS-EXC-TEXT
               WHEN BT-OPEN (BX SX) = ZERO AND RT-PRINCIPAL < ZERO
                   MOVE 'W12' TO WS-EXC-CODE
                   MOVE 'ACH RETURN - NO OPEN ITEM' TO WS-EXC-TEXT
               WHEN BT-OPEN (BX SX) > ZERO AND
                   (BT-VENUE (BX SX) NOT = RT-VENUE OR
                    BT-TRACE (BX SX) NOT = RT-TRACE)
                   MOVE 'W13' TO WS-EXC-CODE
                   MOVE 'ACH RETURN - ITEM CONFLICT' TO WS-EXC-TEXT
               WHEN OTHER
                   PERFORM 1570-POST-RETURN
                   EXIT PARAGRAPH
           END-EVALUATE.
           PERFORM 1590-RETURN-WARNING.

       1570-POST-RETURN.
           MOVE RT-SEQUENCE TO BT-LAST (BX SX).
           IF BT-OPEN (BX SX) = ZERO
               MOVE RT-VENUE TO BT-VENUE (BX SX)
               MOVE RT-TRACE TO BT-TRACE (BX SX)
               MOVE RT-RATE TO BT-RATE (BX SX)
           END-IF.
           IF BT-OPEN (BX SX) + WS-RT-APPLY < ZERO
               COMPUTE WS-RT-APPLY = ZERO - BT-OPEN (BX SX)
               MOVE WS-RT-APPLY TO WS-ED-AMT-S
               MOVE 'W14' TO WS-EXC-CODE
               MOVE 'ACH RETURN - REVERSAL LIMITED' TO WS-EXC-TEXT
               PERFORM 1590-RETURN-WARNING
           END-IF.
           COMPUTE WS-RT-ACCRUAL =
               WS-RT-APPLY * BT-RATE (BX SX) + BT-RESIDUE (BX).
           COMPUTE WS-RT-FEE ROUNDED = WS-RT-ACCRUAL.
           IF WS-RT-APPLY > ZERO AND RT-RATE NOT = BT-RATE (BX SX)
               COMPUTE WS-RT-QUOTED ROUNDED =
                   WS-RT-APPLY * RT-RATE + BT-RESIDUE (BX)
               COMPUTE WS-RT-DIFFERENCE = WS-RT-FEE - WS-RT-QUOTED
               MOVE WS-RT-DIFFERENCE TO WS-ED-AMT-S
               MOVE 'W15' TO WS-EXC-CODE
               MOVE 'ACH RETURN - FEE ADJUSTMENT' TO WS-EXC-TEXT
               PERFORM 1590-RETURN-WARNING
           END-IF.
           COMPUTE BT-RESIDUE (BX) = WS-RT-ACCRUAL - WS-RT-FEE.
           ADD WS-RT-APPLY TO BT-OPEN (BX SX) VT-RETURN-AMT (VX).
           ADD WS-RT-FEE TO VT-BANK-FEE (VX).
           MOVE 1 TO VT-RETURN-LINES (VX).
           IF VT-HAS-CARRY (VX) = 'N'
               MOVE 'Y' TO VT-HAS-CARRY (VX)
               MOVE WS-BUS-DATE TO VT-CARRY-DATE (VX)
           END-IF.

       1590-RETURN-WARNING.
           MOVE RT-TRACE TO WS-EXC-ID.
           MOVE RT-VENUE TO WS-EXC-VENUE.
           MOVE WS-ED-AMT-S TO WS-EXC-AMT.
           PERFORM 2950-WARN.

           COPY ADVPOST.
           COPY ADVPRT.

       1600-OPEN-ACH.
           MOVE WS-BUS-DATE (3:6) TO AFH-CREATE-DATE.
           MOVE CTL-RUN-TIME TO AFH-CREATE-TIME.
           MOVE CTL-FILE-ID-MOD TO AFH-FILE-ID-MOD.
           WRITE ACH-REC FROM ACH-FILE-HEADER.
           MOVE WS-BUS-MM TO WS-MDY6-MM.
           MOVE WS-BUS-DD TO WS-MDY6-DD.
           MOVE WS-BUS-DATE (3:2) TO WS-MDY6-YY.
           MOVE WS-MDY6 TO ABH-DESC-DATE.
           MOVE WS-EFF-DATE (3:6) TO ABH-EFF-DATE.
           MOVE WS-ACH-ODFI TO ABH-ODFI ABC-ODFI WS-TRACE-ODFI.
           MOVE CTL-RUN-NO TO ABH-BATCH-NO ABC-BATCH-NO.
           WRITE ACH-REC FROM ACH-BATCH-HEADER.
           MOVE 2 TO WS-ACH-RECORDS.
       1600-EXIT.
           EXIT.

       2000-VALIDATE.
           OPEN INPUT ID-WORK-FILE ADJ-WORK-FILE.
           PERFORM 2110-READ-ADJUSTMENT.
           MOVE 'N' TO WS-EOF-SW.
           MOVE SPACES TO WS-PREV-ID.
           PERFORM 2100-READ-WORK.
           PERFORM 2200-EDIT-TRANS THRU 2290-EXIT
               UNTIL END-OF-FILE.
           PERFORM 2120-UNMATCHED UNTIL END-OF-ADJUSTMENTS.
           CLOSE ID-WORK-FILE ADJ-WORK-FILE.
       2000-EXIT.
           EXIT.

       2100-READ-WORK.
           READ ID-WORK-FILE
               AT END
                   SET END-OF-FILE TO TRUE
           END-READ.

       2200-EDIT-TRANS.
           PERFORM 2120-UNMATCHED
               UNTIL END-OF-ADJUSTMENTS OR AJ-ID >= TRN-ID.
           ADD 1 TO WS-G-READ.
           IF TRN-ID = WS-PREV-ID
               MOVE 'E04' TO WS-EXC-CODE
               MOVE 'DUPLICATE TRANSACTION ID' TO WS-EXC-TEXT
               PERFORM 2900-REJECT
               GO TO 2280-NEXT.
           MOVE TRN-ID TO WS-PREV-ID.
           IF TRN-AMOUNT NOT NUMERIC
              OR TRN-QTY NOT NUMERIC
              OR TRN-SHOW-DATE NOT NUMERIC
              OR TRN-SHOW-TIME NOT NUMERIC
               MOVE 'E01' TO WS-EXC-CODE
               MOVE 'NON-NUMERIC FIELD' TO WS-EXC-TEXT
               PERFORM 2900-REJECT
               GO TO 2280-NEXT.
           SEARCH ALL WS-VEN-ENTRY
               AT END
                   MOVE 'E02' TO WS-EXC-CODE
                   MOVE 'UNKNOWN VENUE' TO WS-EXC-TEXT
                   PERFORM 2900-REJECT
                   GO TO 2280-NEXT
               WHEN VT-ID (VX) = TRN-VENUE
                   NEXT SENTENCE.
           IF NOT TRN-TYPE-VALID
               MOVE 'E03' TO WS-EXC-CODE
               MOVE 'INVALID TRANSACTION TYPE' TO WS-EXC-TEXT
               PERFORM 2900-REJECT
               GO TO 2280-NEXT.
           EVALUATE TRUE
               WHEN TRN-SALE AND TRN-AMOUNT < ZERO
               WHEN TRN-REFUND AND TRN-AMOUNT > ZERO
               WHEN TRN-CHARGEBACK AND TRN-AMOUNT > ZERO
               WHEN TRN-COMP AND TRN-AMOUNT NOT = ZERO
                   MOVE 'E05' TO WS-EXC-CODE
                   MOVE 'AMOUNT SIGN INVALID FOR TYPE' TO WS-EXC-TEXT
                   PERFORM 2900-REJECT
                   GO TO 2280-NEXT
           END-EVALUATE.
           IF FUNCTION TEST-DATE-YYYYMMDD (TRN-SHOW-DATE) NOT = ZERO
              OR TRN-SHOW-TIME > 2359
               MOVE 'E06' TO WS-EXC-CODE
               MOVE 'INVALID SHOW DATE OR TIME' TO WS-EXC-TEXT
               PERFORM 2900-REJECT
               GO TO 2280-NEXT.
           IF TRN-SALE AND TRN-SHOW-DATE < WS-BUS-DATE
               MOVE 'E07' TO WS-EXC-CODE
               MOVE 'SALE FOR A PAST SHOW' TO WS-EXC-TEXT
               PERFORM 2900-REJECT
               GO TO 2280-NEXT.
           IF TRN-SALE AND VT-CLOSED (VX)
               MOVE 'E08' TO WS-EXC-CODE
               MOVE 'SALE AT A CLOSED VENUE' TO WS-EXC-TEXT
               PERFORM 2900-REJECT
               GO TO 2280-NEXT.
           PERFORM 2210-REVISIONS.
           IF TICKET-VOID
               ADD 1 TO WS-WITHDRAWALS
               GO TO 2280-NEXT.
           MOVE VT-REGION (VX) TO SS-REGION.
           MOVE TRN-VENUE TO SS-VENUE.
           MOVE TRN-SHOW-DATE TO SS-SHOW-DATE.
           MOVE TRN-SHOW-TIME TO SS-SHOW-TIME.
           MOVE TRN-ID TO SS-ID.
           MOVE TRN-TYPE TO SS-TYPE.
           MOVE TRN-QTY TO SS-QTY.
           MOVE TRN-AMOUNT TO SS-AMOUNT.
           MOVE TRN-CHANNEL TO SS-CHANNEL.
           IF TRN-QUOTE NOT = SPACES AND TRN-AMOUNT NOT = ZERO
               PERFORM 2250-EXCHANGE
           END-IF.
           SET WS-VX-NUM TO VX.
           MOVE WS-VX-NUM TO SS-VX.
           RELEASE SS-REC.
       2280-NEXT.
           PERFORM 2100-READ-WORK.
       2290-EXIT.
           EXIT.

           COPY ADJUST.

       2250-EXCHANGE.
           SET DX TO TRN-DESK.
           IF TRN-DESK < 50
               COMPUTE FX-LOCAL = TRN-AMOUNT * TRN-RATE
           ELSE
               COMPUTE FX-LOCAL = TRN-AMOUNT / TRN-RATE
           END-IF.
           COMPUTE FX-TENDER ROUNDED = FX-LOCAL.
           ADD FX-FRACTION (DX) TO FX-LOCAL.
           COMPUTE FX-BOOKED ROUNDED = FX-LOCAL.
           COMPUTE FX-FRACTION (DX) = FX-LOCAL - FX-BOOKED.
           MOVE FX-BOOKED TO SS-AMOUNT.
           IF FX-BOOKED NOT = FX-TENDER
               MOVE 'W16' TO WS-EXC-CODE
               MOVE 'FOREIGN TENDER - RATE ADJUSTMENT'
                   TO WS-EXC-TEXT
               MOVE TRN-ID TO WS-EXC-ID
               MOVE TRN-VENUE TO WS-EXC-VENUE
               MOVE SS-AMOUNT TO WS-ED-AMT-S
               MOVE WS-ED-AMT-S TO WS-EXC-AMT
               PERFORM 2950-WARN
           END-IF.

       2900-REJECT.
           MOVE TRN-ID TO WS-EXC-ID.
           MOVE TRN-VENUE TO WS-EXC-VENUE.
           MOVE TRN-AMOUNT-X TO WS-EXC-AMT.
           ADD 1 TO WS-G-REJECTED WS-G-ERRORS.
           PERFORM 2990-WRITE-EXCEPTION.

       2950-WARN.
           ADD 1 TO WS-G-WARNINGS.
           PERFORM 2990-WRITE-EXCEPTION.

       2990-WRITE-EXCEPTION.
           MOVE WS-EXC-CODE TO EL-CODE.
           MOVE WS-EXC-ID TO EL-ID.
           MOVE WS-EXC-VENUE TO EL-VENUE.
           MOVE WS-EXC-TEXT TO EL-TEXT.
           MOVE WS-EXC-AMT TO EL-AMOUNT.
           WRITE EXCP-LINE FROM EXC-LINE.
           MOVE SPACES TO WS-EXC-ID WS-EXC-VENUE WS-EXC-AMT.

       3000-SETTLE.
           PERFORM 3100-RETURN.
           PERFORM 3200-PROCESS THRU 3200-EXIT
               UNTIL END-OF-SORT.
           IF NOT FIRST-RECORD
               PERFORM 3300-SHOW-BREAK THRU 3300-EXIT
               PERFORM 4000-VENUE-BREAK THRU 4000-EXIT
               PERFORM 3500-REGION-BREAK THRU 3500-EXIT.
       3000-EXIT.
           EXIT.

       3100-RETURN.
           RETURN SETTLE-SORT-FILE
               AT END
                   SET END-OF-SORT TO TRUE
           END-RETURN.

       3200-PROCESS.
           IF FIRST-RECORD
               MOVE 'N' TO WS-FIRST-SW
               PERFORM 3510-START-REGION
               PERFORM 4010-START-VENUE
               PERFORM 3310-START-SHOW
           ELSE
               IF SS-REGION NOT = WS-CUR-REGION
                   PERFORM 3300-SHOW-BREAK THRU 3300-EXIT
                   PERFORM 4000-VENUE-BREAK THRU 4000-EXIT
                   PERFORM 3500-REGION-BREAK THRU 3500-EXIT
                   PERFORM 3510-START-REGION
                   PERFORM 4010-START-VENUE
                   PERFORM 3310-START-SHOW
               ELSE
                   IF SS-VENUE NOT = WS-CUR-VENUE
                       PERFORM 3300-SHOW-BREAK THRU 3300-EXIT
                       PERFORM 4000-VENUE-BREAK THRU 4000-EXIT
                       PERFORM 4010-START-VENUE
                       PERFORM 3310-START-SHOW
                   ELSE
                       IF SS-SHOW-DATE NOT = WS-CUR-SHOW-DATE
                          OR SS-SHOW-TIME NOT = WS-CUR-SHOW-TIME
                           PERFORM 3300-SHOW-BREAK THRU 3300-EXIT
                           PERFORM 3310-START-SHOW
                       END-IF
                   END-IF
               END-IF
           END-IF.
           PERFORM 3210-ACCUMULATE THRU 3210-EXIT.
           ADD 1 TO WS-G-SETTLED.
           PERFORM 3100-RETURN.
       3200-EXIT.
           EXIT.

       3210-ACCUMULATE.
           IF SS-TYPE = 'S'
               ADD SS-QTY TO WS-SH-SOLD
               ADD SS-AMOUNT TO WS-SH-GROSS
               GO TO 3215-ISSUED.
           IF SS-TYPE = 'K'
               ADD SS-QTY TO WS-SH-COMP
               GO TO 3215-ISSUED.
           IF SS-TYPE = 'R'
               ADD SS-QTY TO WS-SH-REF-QTY
               ADD SS-AMOUNT TO WS-SH-REFUNDS
               GO TO 3210-EXIT.
           IF SS-TYPE = 'C'
               ADD SS-AMOUNT TO WS-SH-CHGBK
               ADD 1 TO WS-SH-CB-COUNT
               IF SS-AMOUNT < -500
                   MOVE 'W01' TO WS-EXC-CODE
                   MOVE 'CHARGEBACK OVER 500.00 - REVIEW'
                     TO WS-EXC-TEXT
                   MOVE SS-ID TO WS-EXC-ID
                   MOVE SS-VENUE TO WS-EXC-VENUE
                   MOVE SS-AMOUNT TO WS-ED-AMT-S
                   MOVE WS-ED-AMT-S TO WS-EXC-AMT
                   PERFORM 2950-WARN
               END-IF
               GO TO 3210-EXIT.
           ADD SS-AMOUNT TO WS-SH-EXCH.
           IF SS-CHANNEL NOT = 'KS'
               GO TO 3210-EXIT.
       3215-ISSUED.
           IF SS-CHANNEL = 'KS'
               IF SS-AMOUNT = ZERO
                   NEXT SENTENCE
               END-IF
               ADD 1 TO WS-SH-KIOSK-TXNS
           END-IF
           ADD SS-QTY TO WS-SH-ISSUED.
       3210-EXIT.
           EXIT.

       3300-SHOW-BREAK.
           COMPUTE WS-SH-NET = WS-SH-GROSS + WS-SH-REFUNDS
                             + WS-SH-CHGBK + WS-SH-EXCH.
           PERFORM 3320-TAX-RATE THRU 3320-EXIT.
           COMPUTE WS-SH-TAX ROUNDED = WS-SH-NET * WS-TAX-RATE.
           IF WS-LINE-CTR NOT < WS-BODY-LIMIT
               PERFORM 8500-NEW-PAGE.
           MOVE WS-CUR-SHOW-DATE (5:2) TO WS-MDY6-MM.
           MOVE WS-CUR-SHOW-DATE (7:2) TO WS-MDY6-DD.
           MOVE WS-CUR-SHOW-DATE (3:2) TO WS-MDY6-YY.
           MOVE WS-MDY6 TO SL-SHOW-DATE.
           MOVE WS-CUR-SHOW-HH TO SL-SHOW-HH.
           MOVE WS-CUR-SHOW-MI TO SL-SHOW-MI.
           MOVE WS-SH-SOLD TO SL-SOLD.
           MOVE WS-SH-COMP TO SL-COMP.
           MOVE WS-SH-REF-QTY TO SL-REF.
           MOVE WS-SH-GROSS TO SL-GROSS.
           MOVE WS-SH-REFUNDS TO SL-REFUNDS.
           MOVE WS-SH-CHGBK TO SL-CHGBK.
           MOVE WS-SH-NET TO SL-NET.
           MOVE WS-SH-TAX TO SL-TAX.
           MOVE WS-SH-ISSUED TO SL-ISSUED.
           WRITE STMT-LINE FROM SHOW-LINE AFTER ADVANCING 1 LINE.
           ADD 1 TO WS-LINE-CTR.
           ADD WS-SH-SOLD TO WS-V-SOLD.
           ADD WS-SH-CB-COUNT TO WS-V-CB-COUNT.
           ADD WS-SH-GROSS TO WS-V-GROSS.
           ADD WS-SH-REFUNDS TO WS-V-REFUNDS.
           ADD WS-SH-CHGBK TO WS-V-CHGBK.
           ADD WS-SH-EXCH TO WS-V-EXCH.
           ADD WS-SH-TAX TO WS-V-TAX.
           ADD WS-SH-KIOSK-TXNS TO WS-G-KIOSK.
       3300-EXIT.
           EXIT.

       3310-START-SHOW.
           INITIALIZE WS-SHOW-TOTALS.
           MOVE SS-SHOW-DATE TO WS-CUR-SHOW-DATE.
           MOVE SS-SHOW-TIME TO WS-CUR-SHOW-TIME.

       3320-TAX-RATE.
           MOVE ZERO TO WS-TAX-RATE WS-BEST-EFF.
           MOVE 'N' TO WS-RATE-SW.
           PERFORM VARYING TX FROM 1 BY 1 UNTIL TX > WS-TAX-COUNT
               IF TT-JURIS (TX) = WS-CUR-JURIS
                   IF TT-EFF-DATE (TX) NOT > WS-CUR-SHOW-DATE
                                       AND > WS-BEST-EFF
                       MOVE TT-EFF-DATE (TX) TO WS-BEST-EFF
                       MOVE TT-RATE (TX) TO WS-TAX-RATE
                       SET RATE-FOUND TO TRUE
                   END-IF
               END-IF
           END-PERFORM.
           IF NOT RATE-FOUND AND WS-SH-NET NOT = ZERO
               MOVE 'W05' TO WS-EXC-CODE
               MOVE 'NO TAX RATE FOR SHOW DATE' TO WS-EXC-TEXT
               MOVE WS-CUR-SHOW-DATE TO WS-EXC-ID
               MOVE WS-CUR-VENUE TO WS-EXC-VENUE
               MOVE WS-SH-NET TO WS-ED-AMT-S
               MOVE WS-ED-AMT-S TO WS-EXC-AMT
               PERFORM 2950-WARN.
       3320-EXIT.
           EXIT.

       3500-REGION-BREAK.
           IF WS-LINE-CTR + 2 > WS-BODY-LIMIT
               PERFORM 8500-NEW-PAGE.
           MOVE WS-CUR-REGION TO RT-REGION.
           MOVE WS-R-VENUES TO RT-VENUES.
           MOVE WS-R-NET TO RT-NET.
           MOVE WS-R-FEES TO RT-FEES.
           MOVE WS-R-TAX TO RT-TAX.
           MOVE WS-R-PAID TO RT-PAID.
           WRITE STMT-LINE FROM REG-TOT-LINE AFTER ADVANCING 2 LINES.
           ADD 2 TO WS-LINE-CTR.
       3500-EXIT.
           EXIT.

       3510-START-REGION.
           MOVE SS-REGION TO WS-CUR-REGION.
           INITIALIZE WS-REGION-TOTALS.
           MOVE SPACES TO HDG-2-SECTION.
           SET RX TO 1.
           SEARCH WS-REGION-ENTRY
               AT END
                   STRING 'REGION ' WS-CUR-REGION 'UNKNOWN'
                       DELIMITED BY SIZE INTO HDG-2-SECTION
               WHEN WS-REGION-CODE (RX) = WS-CUR-REGION
                   STRING 'REGION ' WS-CUR-REGION
                          WS-REGION-NAME (RX)
                       DELIMITED BY SIZE INTO HDG-2-SECTION
           END-SEARCH.
           PERFORM 8500-NEW-PAGE.

       4000-VENUE-BREAK.
           SET VX TO WS-CUR-VX.
           MOVE 'Y' TO VT-ACTIVITY (VX).
           ADD 1 TO WS-R-VENUES WS-G-VENUES.
           COMPUTE WS-V-NET = WS-V-GROSS + WS-V-REFUNDS
                            + WS-V-CHGBK + WS-V-EXCH.
           PERFORM 4100-FEES THRU 4100-EXIT.
           IF VT-STATUS (VX) NOT = 'S' OR 'C'
               PERFORM 4200-HOLDBACK THRU 4200-EXIT.
           PERFORM 4300-CARRY THRU 4300-EXIT.
           PERFORM 4400-DISPOSITION THRU 4490-EXIT.
           MOVE WS-V-CARRY-OUT TO VT-NEW-BAL (VX).
           MOVE WS-V-HOLD-BAL TO VT-NEW-HOLD (VX).
           PERFORM 4700-VENUE-SUMMARY THRU 4700-EXIT.
           PERFORM 4800-POST-GL THRU 4800-EXIT.
           ADD WS-V-NET TO WS-R-NET WS-G-NET.
           ADD WS-V-FEE TO WS-R-FEES WS-G-FEES.
           ADD WS-V-TAX TO WS-R-TAX WS-G-TAX.
           ADD WS-V-PAID TO WS-R-PAID.
           ADD WS-V-HOLD TO WS-G-HOLD.
           ADD WS-V-RELEASE TO WS-G-RELEASE.
           ADD WS-V-CARRY-OUT TO WS-G-CARRIED.
       4000-EXIT.
           EXIT.

       4010-START-VENUE.
           MOVE SS-VENUE TO WS-CUR-VENUE.
           MOVE SS-VX TO WS-CUR-VX.
           SET VX TO WS-CUR-VX.
           MOVE VT-JURIS (VX) TO WS-CUR-JURIS.
           INITIALIZE WS-VENUE-TOTALS.
           IF WS-LINE-CTR + 3 > WS-BODY-LIMIT
               PERFORM 8500-NEW-PAGE.
           PERFORM 4020-VENUE-HEADER.

       4020-VENUE-HEADER.
           MOVE VT-ID (VX) TO VH-ID.
           MOVE VT-NAME (VX) TO VH-NAME.
           MOVE VT-PLAN (VX) TO VH-PLAN.
           MOVE VT-JURIS (VX) TO VH-JURIS.
           EVALUATE TRUE
               WHEN VT-ACTIVE (VX)
                   MOVE 'ACTIVE' TO VH-STATUS
               WHEN VT-SUSPENDED (VX)
                   MOVE 'SUSPENDED' TO VH-STATUS
               WHEN VT-CLOSED (VX)
                   MOVE 'CLOSED' TO VH-STATUS
               WHEN OTHER
                   MOVE VT-STATUS (VX) TO VH-STATUS
           END-EVALUATE.
           WRITE STMT-LINE FROM VEN-HDR-LINE AFTER ADVANCING 2 LINES.
           ADD 2 TO WS-LINE-CTR.

       4100-FEES.
           MOVE ZERO TO WS-V-FEE WS-V-PCT-FEE WS-V-REF-FEE
                        WS-V-CB-FEES.
           SEARCH ALL WS-FEE-ENTRY
               AT END
                   MOVE 'W08' TO WS-EXC-CODE
                   MOVE 'FEE PLAN NOT ON FILE - NO FEES'
                     TO WS-EXC-TEXT
                   MOVE VT-ID (VX) TO WS-EXC-VENUE
                   PERFORM 2950-WARN
                   GO TO 4100-EXIT
               WHEN FT-CODE (FX) = VT-PLAN (VX)
                   CONTINUE
           END-SEARCH.
           COMPUTE WS-V-FEE = WS-V-SOLD * FT-PER-TICKET (FX).
           IF WS-V-NET > ZERO
               MOVE FT-TIER-COUNT (FX) TO WS-TIER
               PERFORM VARYING WS-T FROM FT-TIER-COUNT (FX) BY -1
                       UNTIL WS-T < 1
                   IF WS-V-NET < FT-TIER-LIMIT (FX, WS-T)
                       MOVE WS-T TO WS-TIER
                   END-IF
               END-PERFORM
               COMPUTE WS-V-PCT-FEE =
                       WS-V-NET * FT-TIER-PCT (FX, WS-TIER)
               ADD WS-V-PCT-FEE TO WS-V-FEE
           END-IF.
           IF FT-CAP (FX) > ZERO AND WS-V-FEE > FT-CAP (FX)
               MOVE FT-CAP (FX) TO WS-V-FEE.
           IF WS-V-SOLD > ZERO AND WS-V-FEE < FT-FLOOR (FX)
               MOVE FT-FLOOR (FX) TO WS-V-FEE.
           COMPUTE WS-V-REF-FEE = WS-V-REFUNDS * FT-REFUND-PCT (FX).
           SUBTRACT WS-V-REF-FEE FROM WS-V-FEE.
           COMPUTE WS-V-CB-FEES = WS-V-CB-COUNT * FT-CB-FEE (FX).
           ADD WS-V-CB-FEES TO WS-V-FEE.
       4100-EXIT.
           EXIT.

       4200-HOLDBACK.
           IF WS-V-NET NOT > ZERO
               GO TO 4200-EXIT.
           COMPUTE WS-V-HOLD = (WS-V-NET - WS-V-FEE - WS-V-TAX)
                             * VT-HOLD-PCT (VX).
       4200-EXIT.
           EXIT.

       4300-CARRY.
           MOVE VT-CARRY-BAL (VX) TO WS-V-CARRY-IN.
           COMPUTE WS-V-HOLD-BAL = VT-CARRY-HOLD (VX) + WS-V-HOLD.
           MOVE ZERO TO WS-V-RELEASE.
           IF VT-CLOSED (VX)
              OR (MONTH-END AND VT-ACTIVE (VX))
               MOVE WS-V-HOLD-BAL TO WS-V-RELEASE
               MOVE ZERO TO WS-V-HOLD-BAL
           END-IF.
           COMPUTE WS-V-PAYABLE = WS-V-NET - WS-V-FEE - WS-V-TAX
                                - WS-V-HOLD + WS-V-CARRY-IN
                                + WS-V-RELEASE + VT-RETURN-AMT (VX)
                                - VT-BANK-FEE (VX) + VT-ADVANCE (VX).
       4300-EXIT.
           EXIT.

       4400-DISPOSITION.
           MOVE SPACES TO WS-DISPOSITION.
           MOVE ZERO TO WS-V-PAID WS-V-CARRY-OUT WS-V-WRITE-OFF.
           IF VT-SUSPENDED (VX)
               MOVE 'PAYMENT SUSPENDED - CARRIED FORWARD'
                 TO WS-DISPOSITION
               GO TO 4440-CARRY-FORWARD.
           IF VT-CLOSED (VX)
               GO TO 4420-FINAL-SETTLEMENT.
           IF WS-V-PAYABLE NOT < VT-MIN-PAYOUT (VX)
              AND WS-V-PAYABLE > ZERO
               GO TO 4410-PAY.
           GO TO 4440-CARRY-FORWARD.
       4410-PAY.
           PERFORM 4500-PAY THRU 4500-EXIT.
           GO TO 4490-EXIT.
       4420-FINAL-SETTLEMENT.
           MOVE 'D' TO VT-CARRY-ACTION (VX).
           IF WS-V-PAYABLE > ZERO
               PERFORM 4500-PAY THRU 4500-EXIT
           ELSE
               IF WS-V-PAYABLE < ZERO
                   PERFORM 4600-WRITE-OFF THRU 4600-EXIT.
       4440-CARRY-FORWARD.
           MOVE WS-V-PAYABLE TO WS-V-CARRY-OUT.
           IF WS-V-PAYABLE < ZERO
               MOVE 'W02' TO WS-EXC-CODE
               MOVE 'NEGATIVE BALANCE CARRIED' TO WS-EXC-TEXT
               MOVE VT-ID (VX) TO WS-EXC-VENUE
               MOVE WS-V-PAYABLE TO WS-ED-AMT-S
               MOVE WS-ED-AMT-S TO WS-EXC-AMT
               PERFORM 2950-WARN
               IF WS-DISPOSITION = SPACES
                   MOVE WS-V-PAYABLE TO WS-ED-AMT-U
                   STRING 'OWED BY VENUE - CARRIED FORWARD '
                          WS-ED-AMT-U
                       DELIMITED BY SIZE INTO WS-DISPOSITION
               END-IF
           ELSE
               IF WS-V-PAYABLE > ZERO AND VT-ACTIVE (VX)
                   MOVE 'W04' TO WS-EXC-CODE
                   MOVE 'BELOW MINIMUM PAYOUT - CARRIED'
                     TO WS-EXC-TEXT
                   MOVE VT-ID (VX) TO WS-EXC-VENUE
                   MOVE WS-V-PAYABLE TO WS-ED-AMT-S
                   MOVE WS-ED-AMT-S TO WS-EXC-AMT
                   PERFORM 2950-WARN
                   IF WS-DISPOSITION = SPACES
                       MOVE WS-V-PAYABLE TO WS-ED-AMT-U
                       STRING 'BELOW MINIMUM - CARRIED FORWARD '
                              WS-ED-AMT-U
                           DELIMITED BY SIZE INTO WS-DISPOSITION
                   END-IF
               END-IF
           END-IF.
       4490-EXIT.
           EXIT.

       4500-PAY.
           MOVE WS-V-PAYABLE TO WS-V-PAID.
           IF VT-PAY-METHOD (VX) = 'K' OR VT-ROUTING (VX) = ZERO
               PERFORM 4520-CHECK
               GO TO 4500-EXIT.
           MOVE VT-ROUTING (VX) TO WS-ROUTING.
           COMPUTE WS-ABA-SUM = 3 * (WS-RD (1) + WS-RD (4) + WS-RD (7))
                              + 7 * (WS-RD (2) + WS-RD (5) + WS-RD (8))
                              + WS-RD (3) + WS-RD (6) + WS-RD (9).
           IF FUNCTION MOD (WS-ABA-SUM, 10) NOT = ZERO
               MOVE 'W07' TO WS-EXC-CODE
               MOVE 'ROUTING NO. INVALID - CHECK SENT' TO WS-EXC-TEXT
               MOVE VT-ID (VX) TO WS-EXC-VENUE
               MOVE WS-V-PAID TO WS-ED-AMT-S
               MOVE WS-ED-AMT-S TO WS-EXC-AMT
               PERFORM 2950-WARN
               PERFORM 4520-CHECK
               GO TO 4500-EXIT.
           PERFORM 4510-ACH-ENTRY.
       4500-EXIT.
           EXIT.

       4510-ACH-ENTRY.
           IF VT-ACCT-TYPE (VX) = 'S'
               MOVE '32' TO AE-TRAN-CODE
           ELSE
               MOVE '22' TO AE-TRAN-CODE
           END-IF.
           MOVE WS-RDFI-ID TO AE-RDFI-ID.
           MOVE WS-RDFI-CHECK TO AE-CHECK-DIGIT.
           MOVE VT-ACCOUNT (VX) TO AE-ACCOUNT.
           COMPUTE AE-AMOUNT = WS-V-PAID * 100.
           MOVE SPACES TO AE-INDIVIDUAL-ID.
           STRING 'HL' VT-ID (VX) WS-BUS-DATE (3:6)
               DELIMITED BY SIZE INTO AE-INDIVIDUAL-ID.
           MOVE FUNCTION UPPER-CASE (VT-NAME (VX)) TO AE-NAME.
           MOVE WS-TRACE-SEQ TO WS-TRACE-SEQ-OUT.
           MOVE WS-TRACE-NO TO AE-TRACE.
           ADD 1 TO WS-TRACE-SEQ.
           WRITE ACH-REC FROM ACH-ENTRY.
           ADD 1 TO WS-ENTRY-COUNT WS-ACH-RECORDS WS-G-ACH-COUNT.
           ADD WS-RDFI-ID TO WS-ENTRY-HASH.
           ADD AE-AMOUNT TO WS-ACH-CREDIT-TOTAL.
           ADD WS-V-PAID TO WS-G-ACH-TOTAL.
           MOVE SPACES TO WS-DISPOSITION.
           STRING 'PAID BY ACH  TRACE ' WS-TRACE-NO
               DELIMITED BY SIZE INTO WS-DISPOSITION.

       4520-CHECK.
           MOVE WS-V-PAID TO WS-ED-CHECK.
           MOVE SPACES TO WS-DISPOSITION.
           STRING 'PAID BY CHECK NO. ' WS-CHECK-NO
                  '  AMOUNT ' WS-ED-CHECK
               DELIMITED BY SIZE INTO WS-DISPOSITION.
           ADD 1 TO WS-CHECK-NO WS-G-CHK-COUNT.
           ADD WS-V-PAID TO WS-G-CHK-TOTAL.

       4600-WRITE-OFF.
           MOVE WS-V-PAYABLE TO WS-V-WRITE-OFF.
           ADD WS-V-PAYABLE TO WS-G-WRITTEN-OFF.
           MOVE 'W03' TO WS-EXC-CODE.
           MOVE 'VENUE CLOSED - BALANCE WRITTEN OFF' TO WS-EXC-TEXT.
           MOVE VT-ID (VX) TO WS-EXC-VENUE.
           MOVE WS-V-PAYABLE TO WS-ED-AMT-S.
           MOVE WS-ED-AMT-S TO WS-EXC-AMT.
           PERFORM 2950-WARN.
           MOVE WS-V-PAYABLE TO WS-ED-AMT-U.
           MOVE SPACES TO WS-DISPOSITION.
           STRING 'FINAL SETTLEMENT - WRITTEN OFF ' WS-ED-AMT-U
               DELIMITED BY SIZE INTO WS-DISPOSITION.
       4600-EXIT.
           EXIT.

       4700-VENUE-SUMMARY.
           IF WS-LINE-CTR + 5 + VT-RETURN-LINES (VX)
              + VT-ADV-LINES (VX) > WS-BODY-LIMIT
               PERFORM 8500-NEW-PAGE.
           MOVE WS-V-GROSS TO S1-GROSS.
           MOVE WS-V-REFUNDS TO S1-REFUNDS.
           MOVE WS-V-CHGBK TO S1-CHGBK.
           MOVE WS-V-CB-COUNT TO S1-CB-COUNT.
           WRITE STMT-LINE FROM SUM-LINE-1 AFTER ADVANCING 2 LINES.
           MOVE WS-V-NET TO S2-NET.
           MOVE WS-V-FEE TO S2-FEES.
           MOVE WS-V-TAX TO S2-TAX.
           WRITE STMT-LINE FROM SUM-LINE-2 AFTER ADVANCING 1 LINE.
           MOVE WS-V-HOLD TO S3-HOLD.
           MOVE WS-V-RELEASE TO S3-RELEASE.
           MOVE WS-V-CARRY-IN TO S3-CARRY-IN.
           WRITE STMT-LINE FROM SUM-LINE-3 AFTER ADVANCING 1 LINE.
           PERFORM 4710-BANK-LINE.
           MOVE WS-V-PAYABLE TO S4-PAYABLE.
           MOVE WS-DISPOSITION TO S4-DISPOSITION.
           WRITE STMT-LINE FROM SUM-LINE-4 AFTER ADVANCING 1 LINE.
           ADD 5 TO WS-LINE-CTR.
       4700-EXIT.
           EXIT.

       4710-BANK-LINE.
           IF VT-RETURN-LINES (VX) = 1
               MOVE VT-RETURN-AMT (VX) TO BL-PRINCIPAL
               MOVE VT-BANK-FEE (VX) TO BL-FEE
               COMPUTE BL-ADJUST = VT-RETURN-AMT (VX)
                                 - VT-BANK-FEE (VX)
               WRITE STMT-LINE FROM BANK-LINE AFTER ADVANCING 1 LINE
               ADD 1 TO WS-LINE-CTR
           END-IF.

           IF VT-ADV-LINES (VX) = 1
               MOVE VT-ADVANCE (VX) TO AL-AMOUNT
               MOVE VT-ADV-COUNT (VX) TO AL-COUNT
               WRITE STMT-LINE FROM ADVANCE-LINE AFTER ADVANCING 1
               ADD 1 TO WS-LINE-CTR
           END-IF.

       4800-POST-GL.
           MOVE '101500' TO WS-GL-ACCT.
           MOVE 'TICKET SALES CLEARING' TO WS-GL-DESC.
           MOVE WS-V-NET TO WS-GL-AMT.
           PERFORM 4810-GL-LINE THRU 4810-EXIT.
           MOVE '410100' TO WS-GL-ACCT.
           MOVE 'SERVICE FEES' TO WS-GL-DESC.
           COMPUTE WS-GL-AMT = ZERO - WS-V-FEE.
           PERFORM 4810-GL-LINE THRU 4810-EXIT.
           MOVE '215000' TO WS-GL-ACCT.
           MOVE 'TICKET TAX PAYABLE' TO WS-GL-DESC.
           COMPUTE WS-GL-AMT = ZERO - WS-V-TAX.
           PERFORM 4810-GL-LINE THRU 4810-EXIT.
           MOVE '218000' TO WS-GL-ACCT.
           MOVE 'HOLDBACK RESERVE' TO WS-GL-DESC.
           COMPUTE WS-GL-AMT = ZERO - WS-V-HOLD.
           PERFORM 4810-GL-LINE THRU 4810-EXIT.
           MOVE '218000' TO WS-GL-ACCT.
           MOVE 'HOLDBACK RELEASED' TO WS-GL-DESC.
           MOVE WS-V-RELEASE TO WS-GL-AMT.
           PERFORM 4810-GL-LINE THRU 4810-EXIT.
           MOVE '111600' TO WS-GL-ACCT.
           MOVE 'ACH RETURN SUSPENSE' TO WS-GL-DESC.
           MOVE VT-RETURN-AMT (VX) TO WS-GL-AMT.
           PERFORM 4810-GL-LINE THRU 4810-EXIT.
           MOVE '410200' TO WS-GL-ACCT.
           MOVE 'BANK RETURN FEES' TO WS-GL-DESC.
           COMPUTE WS-GL-AMT = ZERO - VT-BANK-FEE (VX).
           PERFORM 4810-GL-LINE THRU 4810-EXIT.
           MOVE '115400' TO WS-GL-ACCT.
           MOVE 'MERCHANT ADVANCES' TO WS-GL-DESC.
           MOVE VT-ADVANCE (VX) TO WS-GL-AMT.
           PERFORM 4810-GL-LINE THRU 4810-EXIT.
           MOVE '205000' TO WS-GL-ACCT.
           MOVE 'VENUE PAYABLE' TO WS-GL-DESC.
           COMPUTE WS-GL-AMT = WS-V-CARRY-IN - WS-V-PAYABLE.
           PERFORM 4810-GL-LINE THRU 4810-EXIT.
           IF WS-V-PAID NOT = ZERO
               MOVE '205000' TO WS-GL-ACCT
               MOVE 'VENUE PAYOUT' TO WS-GL-DESC
               MOVE WS-V-PAID TO WS-GL-AMT
               PERFORM 4810-GL-LINE THRU 4810-EXIT
               MOVE '101000' TO WS-GL-ACCT
               MOVE 'OPERATING CASH' TO WS-GL-DESC
               COMPUTE WS-GL-AMT = ZERO - WS-V-PAID
               PERFORM 4810-GL-LINE THRU 4810-EXIT
           END-IF.
           IF WS-V-WRITE-OFF NOT = ZERO
               MOVE '205000' TO WS-GL-ACCT
               MOVE 'BALANCE WRITTEN OFF' TO WS-GL-DESC
               MOVE WS-V-WRITE-OFF TO WS-GL-AMT
               PERFORM 4810-GL-LINE THRU 4810-EXIT
               MOVE '690000' TO WS-GL-ACCT
               MOVE 'BAD DEBT EXPENSE' TO WS-GL-DESC
               COMPUTE WS-GL-AMT = ZERO - WS-V-WRITE-OFF
               PERFORM 4810-GL-LINE THRU 4810-EXIT
           END-IF.
       4800-EXIT.
           EXIT.

       4810-GL-LINE.
           IF WS-GL-AMT = ZERO
               GO TO 4810-EXIT.
           MOVE 'D' TO GL-REC-TYPE.
           MOVE WS-BUS-DATE TO GL-DATE.
           MOVE WS-GL-ACCT TO GL-ACCOUNT.
           MOVE VT-ID (VX) TO GL-VENUE.
           MOVE WS-GL-AMT TO GL-AMOUNT.
           MOVE WS-GL-DESC TO GL-DESC.
           WRITE GL-REC.
           ADD 1 TO WS-GL-COUNT.
           IF WS-GL-AMT > ZERO
               ADD WS-GL-AMT TO WS-GL-DEBITS
           ELSE
               SUBTRACT WS-GL-AMT FROM WS-GL-CREDITS
           END-IF.
       4810-EXIT.
           EXIT.

       5000-IDLE-VENUES.
           PERFORM 5100-IDLE-VENUE THRU 5100-EXIT
               VARYING VX FROM 1 BY 1 UNTIL VX > WS-VEN-COUNT.
       5000-EXIT.
           EXIT.

       5100-IDLE-VENUE.
           IF VT-ACTIVITY (VX) = 'Y' OR VT-HAS-CARRY (VX) = 'N'
               GO TO 5100-EXIT.
           IF WS-IDLE-HDR-SW = 'N'
               MOVE 'Y' TO WS-IDLE-HDR-SW
               MOVE 'VENUES WITHOUT ACTIVITY' TO HDG-2-SECTION
               PERFORM 8500-NEW-PAGE.
           INITIALIZE WS-VENUE-TOTALS.
           PERFORM 4300-CARRY THRU 4300-EXIT.
           PERFORM 4400-DISPOSITION THRU 4490-EXIT.
           MOVE WS-V-CARRY-OUT TO VT-NEW-BAL (VX).
           MOVE WS-V-HOLD-BAL TO VT-NEW-HOLD (VX).
           IF WS-LINE-CTR + 4 + VT-RETURN-LINES (VX)
              + VT-ADV-LINES (VX) > WS-BODY-LIMIT
               PERFORM 8500-NEW-PAGE.
           PERFORM 4020-VENUE-HEADER.
           PERFORM 4710-BANK-LINE.
           MOVE WS-V-CARRY-IN TO IL-CARRY-IN.
           MOVE WS-V-RELEASE TO IL-RELEASE.
           MOVE WS-V-PAYABLE TO IL-PAYABLE.
           WRITE STMT-LINE FROM IDLE-LINE AFTER ADVANCING 1 LINE.
           MOVE WS-DISPOSITION TO IL-DISPOSITION.
           WRITE STMT-LINE FROM IDLE-LINE-2 AFTER ADVANCING 1 LINE.
           ADD 2 TO WS-LINE-CTR.
           PERFORM 4800-POST-GL THRU 4800-EXIT.
           ADD WS-V-RELEASE TO WS-G-RELEASE.
           ADD WS-V-CARRY-OUT TO WS-G-CARRIED.
       5100-EXIT.
           EXIT.

       6000-SUMMARY-PAGE.
           MOVE 'SETTLEMENT SUMMARY' TO HDG-2-SECTION.
           PERFORM 8500-NEW-PAGE.
           MOVE SPACES TO SM-VALUE-2.
           MOVE 'TRANSACTIONS READ' TO SM-LABEL.
           MOVE WS-G-READ TO WS-ED-COUNT.
           MOVE WS-ED-COUNT TO SM-VALUE.
           WRITE STMT-LINE FROM SUM-PAGE-LINE AFTER ADVANCING 2 LINES.
           MOVE 'TRANSACTIONS SETTLED' TO SM-LABEL.
           MOVE WS-G-SETTLED TO WS-ED-COUNT.
           MOVE WS-ED-COUNT TO SM-VALUE.
           PERFORM 6100-SUMMARY-LINE.
           MOVE 'TRANSACTIONS REJECTED' TO SM-LABEL.
           MOVE WS-G-REJECTED TO WS-ED-COUNT.
           MOVE WS-ED-COUNT TO SM-VALUE.
           PERFORM 6100-SUMMARY-LINE.
           IF WS-WITHDRAWALS > ZERO
               MOVE 'TRANSACTIONS WITHDRAWN' TO SM-LABEL
               MOVE WS-WITHDRAWALS TO WS-ED-COUNT
               MOVE WS-ED-COUNT TO SM-VALUE
               PERFORM 6100-SUMMARY-LINE
           END-IF.
           MOVE 'KIOSK TRANSACTIONS' TO SM-LABEL.
           MOVE WS-G-KIOSK TO WS-ED-COUNT.
           MOVE WS-ED-COUNT TO SM-VALUE.
           PERFORM 6100-SUMMARY-LINE.
           MOVE 'VENUES SETTLED' TO SM-LABEL.
           MOVE WS-G-VENUES TO WS-ED-COUNT.
           MOVE WS-ED-COUNT TO SM-VALUE.
           PERFORM 6100-SUMMARY-LINE.
           MOVE 'NET SALES' TO SM-LABEL.
           MOVE WS-G-NET TO WS-ED-BIG-S.
           MOVE WS-ED-BIG-S TO SM-VALUE.
           PERFORM 6100-SUMMARY-LINE.
           MOVE 'SERVICE FEES' TO SM-LABEL.
           MOVE WS-G-FEES TO WS-ED-BIG-S.
           MOVE WS-ED-BIG-S TO SM-VALUE.
           PERFORM 6100-SUMMARY-LINE.
           MOVE 'TICKET TAX' TO SM-LABEL.
           MOVE WS-G-TAX TO WS-ED-BIG-S.
           MOVE WS-ED-BIG-S TO SM-VALUE.
           PERFORM 6100-SUMMARY-LINE.
           MOVE 'HOLDBACK RESERVED' TO SM-LABEL.
           MOVE WS-G-HOLD TO WS-ED-BIG-U.
           MOVE WS-ED-BIG-U TO SM-VALUE.
           PERFORM 6100-SUMMARY-LINE.
           MOVE 'HOLDBACK RELEASED' TO SM-LABEL.
           MOVE WS-G-RELEASE TO WS-ED-BIG-U.
           MOVE WS-ED-BIG-U TO SM-VALUE.
           PERFORM 6100-SUMMARY-LINE.
           MOVE 'ACH CREDITS' TO SM-LABEL.
           MOVE WS-G-ACH-COUNT TO WS-ED-COUNT.
           MOVE WS-ED-COUNT TO SM-VALUE.
           MOVE WS-G-ACH-TOTAL TO WS-ED-BIG-D.
           MOVE WS-ED-BIG-D TO SM-VALUE-2.
           PERFORM 6100-SUMMARY-LINE.
           MOVE 'CHECKS ISSUED' TO SM-LABEL.
           MOVE WS-G-CHK-COUNT TO WS-ED-COUNT.
           MOVE WS-ED-COUNT TO SM-VALUE.
           MOVE WS-G-CHK-TOTAL TO WS-ED-BIG-D.
           MOVE WS-ED-BIG-D TO SM-VALUE-2.
           PERFORM 6100-SUMMARY-LINE.
           MOVE SPACES TO SM-VALUE-2.
           MOVE 'BALANCES CARRIED FORWARD' TO SM-LABEL.
           MOVE WS-G-CARRIED TO WS-ED-BIG-S.
           MOVE WS-ED-BIG-S TO SM-VALUE.
           PERFORM 6100-SUMMARY-LINE.
           MOVE 'BALANCES WRITTEN OFF' TO SM-LABEL.
           MOVE WS-G-WRITTEN-OFF TO WS-ED-BIG-U.
           MOVE WS-ED-BIG-U TO SM-VALUE.
           PERFORM 6100-SUMMARY-LINE.
           MOVE 'ERRORS' TO SM-LABEL.
           MOVE WS-G-ERRORS TO WS-ED-COUNT.
           MOVE WS-ED-COUNT TO SM-VALUE.
           PERFORM 6100-SUMMARY-LINE.
           MOVE 'WARNINGS' TO SM-LABEL.
           MOVE WS-G-WARNINGS TO WS-ED-COUNT.
           MOVE WS-ED-COUNT TO SM-VALUE.
           PERFORM 6100-SUMMARY-LINE.
           MOVE 'ACH EFFECTIVE DATE' TO SM-LABEL.
           MOVE WS-EFF-DATE (5:2) TO WS-MDY-MM.
           MOVE WS-EFF-DATE (7:2) TO WS-MDY-DD.
           MOVE WS-EFF-DATE (1:4) TO WS-MDY-CCYY.
           MOVE WS-MDY TO WS-ED-DATE.
           MOVE WS-ED-DATE TO SM-VALUE.
           PERFORM 6100-SUMMARY-LINE.
           IF MONTH-END
               MOVE 'MONTH-END HOLDBACK RELEASE' TO SM-LABEL
               MOVE 'APPLIED' TO SM-VALUE
               PERFORM 6100-SUMMARY-LINE.
       6000-EXIT.
           EXIT.

       6100-SUMMARY-LINE.
           WRITE STMT-LINE FROM SUM-PAGE-LINE AFTER ADVANCING 1 LINE.

       7000-CARRY-OUT.
           PERFORM VARYING VX FROM 1 BY 1 UNTIL VX > WS-VEN-COUNT
               IF VT-CARRY-ACTION (VX) NOT = 'D'
                  AND (VT-ACTIVITY (VX) = 'Y'
                       OR VT-HAS-CARRY (VX) = 'Y')
                  AND (VT-NEW-BAL (VX) NOT = ZERO
                       OR VT-NEW-HOLD (VX) NOT = ZERO)
                   MOVE VT-ID (VX) TO CO-VENUE
                   MOVE VT-NEW-BAL (VX) TO CO-BALANCE
                   MOVE VT-NEW-HOLD (VX) TO CO-HOLDBACK
                   IF VT-ACTIVITY (VX) = 'Y'
                       MOVE WS-BUS-DATE TO CO-LAST-DATE
                   ELSE
                       MOVE VT-CARRY-DATE (VX) TO CO-LAST-DATE
                   END-IF
                   WRITE CO-REC
               END-IF
           END-PERFORM.
       7000-EXIT.
           EXIT.

       8000-CLOSE-ACH.
           MOVE WS-ENTRY-COUNT TO ABC-ENTRY-COUNT.
           MOVE WS-ENTRY-HASH TO ABC-ENTRY-HASH.
           MOVE WS-ACH-CREDIT-TOTAL TO ABC-CREDIT-TOTAL.
           WRITE ACH-REC FROM ACH-BATCH-CONTROL.
           ADD 2 TO WS-ACH-RECORDS.
           DIVIDE WS-ACH-RECORDS BY 10 GIVING WS-ACH-BLOCKS
               REMAINDER WS-ACH-REM.
           IF WS-ACH-REM > ZERO
               ADD 1 TO WS-ACH-BLOCKS.
           MOVE WS-ACH-BLOCKS TO AFC-BLOCK-COUNT.
           MOVE WS-ENTRY-COUNT TO AFC-ENTRY-COUNT.
           MOVE WS-ENTRY-HASH TO AFC-ENTRY-HASH.
           MOVE WS-ACH-CREDIT-TOTAL TO AFC-CREDIT-TOTAL.
           WRITE ACH-REC FROM ACH-FILE-CONTROL.
           COMPUTE WS-ACH-FILL = WS-ACH-BLOCKS * 10 - WS-ACH-RECORDS.
           PERFORM WS-ACH-FILL TIMES
               MOVE ALL '9' TO ACH-REC
               WRITE ACH-REC
           END-PERFORM.
       8000-EXIT.
           EXIT.

       8500-NEW-PAGE.
           ADD 1 TO WS-PAGE-NO.
           MOVE WS-PAGE-NO TO HDG-1-PAGE.
           WRITE STMT-LINE FROM HDG-1 AFTER ADVANCING PAGE.
           WRITE STMT-LINE FROM HDG-2 AFTER ADVANCING 1 LINE.
           WRITE STMT-LINE FROM HDG-3 AFTER ADVANCING 2 LINES.
           WRITE STMT-LINE FROM HDG-4 AFTER ADVANCING 1 LINE.
           MOVE 5 TO WS-LINE-CTR.

       9000-TERMINATE.
           MOVE 'T' TO GLT-REC-TYPE.
           MOVE WS-BUS-DATE TO GLT-DATE.
           MOVE WS-GL-COUNT TO GLT-COUNT.
           MOVE WS-GL-DEBITS TO GLT-DEBITS.
           MOVE WS-GL-CREDITS TO GLT-CREDITS.
           WRITE GL-TRAILER.
           COMPUTE ET-TOTAL = WS-G-ERRORS + WS-G-WARNINGS.
           MOVE WS-G-ERRORS TO ET-ERRORS.
           MOVE WS-G-WARNINGS TO ET-WARNINGS.
           WRITE EXCP-LINE FROM EXC-TRAILER.
           CLOSE STMT-FILE ACH-FILE GL-FILE CARRY-OUT-FILE EXCP-FILE.
           DISPLAY 'SETTLE: BUSINESS DATE ' WS-BUS-DATE ' COMPLETE'.
       9000-EXIT.
           EXIT.
