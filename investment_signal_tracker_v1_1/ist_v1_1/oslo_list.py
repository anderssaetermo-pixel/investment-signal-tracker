"""Oslo instrument directory, 2026-12-17. https://live.euronext.com/en/markets/oslo/equities/list
Local labels and broad peer groups for screening. Symbols are candidates for Yahoo mapping.
"""
MAIN="Oslo Børs"
EXPAND="Euronext Expand"
GROWTH="Euronext Growth"
EXTRA={}
VENUE={}

def register(venue,rows):
    for row in rows.strip().splitlines():
        sector,*entries=row.split("|")
        for e in entries:
            ticker,name=e.split(" ",1)
            s=ticker+".OL"
            assert s not in EXTRA
            EXTRA[s]=(name,MAIN,"NOK",sector)
            VENUE[s]=venue

register(GROWTH,"""
Finans|AASB Aasen Sparebank|FFSB Flekkefjord Sparebank|GRONG Grong Sparebank|INSTA Instabank|KRAB Kraft Bank|NISB Nidaros Sparebank|PLGC Pelagic Credit|ROMER Romerike Sparebank|SB68 Sparebank 68 grader nord|TINDE Tinde Sparebank
Sjømat|ANDF Andfjord Salmon|AFISH Arctic Fish|BARRA Barramundi Group|GIGA Gigante Salmon|ISLAX Icelandic Salmon|KLDVK Kaldvik|MAS Måsøval|NCOD Norcod|NOAP Nordic Aqua Partners|NOHAL Nordic Halibut|PLCAN Pelican Aqua|PROXI Proximar Seafood|KING The Kingfish Company
Shipping|ADS ADS Maritime Holding|CTUS Cetus Maritime|HKY Havila Kystruten|OMC OMC Tankers|STST Stainless Tankers|VLCC Volare Shipping|WEST Western Bulk Chartering
Energi|GKP Gulf Keystone Petroleum|NGS Nord Gas Solutions|QGAS Questerre Energy pref|SNM ShaMaran Petroleum|ZENA Zenith Energy
Oljeservice|DDRIL Dolphin Drilling|GEOS Golden Energy Offshore|JACK Jacktel|NORAM NorAm Drilling|SEA1 Sea1 Offshore|VTURA Ventura Offshore
Fornybar|EAM EAM Solar|ENERG Energeia|MPCES MPC Energy Solutions|OCEAN Ocean GeoLoop|OSUN Ocean Sun|REFL ReFuels|SKAND Skandia Greenpower
Teknologi og telekom|ACED Ace Digital|AIX Ayfie International|CODE CodeLab Capital|CYVIZ Cyviz|HUDL Huddlestock Fintech|HDLY Huddly|INDCT Induct|LOKO Lokotech Group|MDATA Magnora Data Center|NORDH Nordhealth|NTG Nordic Technology|NBX Norwegian Block Exchange|OMDA Omda|XPLRA Xplora Technologies
Helse|ABS Arctic Bioscience|INIFY Inify Laboratories|LYTIX Lytix Biopharma|SOFTX SoftOx Solutions
Industri og materialer|AJAXR Ajax Resources|AKOBO Akobo Minerals|BCS Bergen Carbon Solutions|BMA Byggma|CAMBI Cambi|DSRT Desert Control|GOLDR Gold Road International|GEM Green Minerals|HAV HAV Group|ININ ININ Group|MVW M Vest Water|NTI Norsk Titanium|POLAR Polar Resources|PYRUM Pyrum Innovations
Forbruk og eiendom|BALT Baltic Sea Properties|BSP Black Sea Property|LUMI Lumi Education
Øvrige|DVD 3030 DVD|NOSN NOS Nova
""")
register(EXPAND,"""
Teknologi og telekom|5PG 5th Planet Games
Shipping|HUNT Hunter Group
Energi|NORTH North Energy
Helse|ABTEC Aqua Bio Technology|OBSRV Observe Medical
Finans|NOFIN Nordic Financials
Forbruk og eiendom|PPG Pioneer Property|ROM RomReal
Øvrige|ALNG ALNG
""")
register(MAIN,"""
Finans|ABG ABG Sundal Collier|AURG Aurskog Sparebank|ACR Axactor|B2I B2 Impact|BIEN Bien Sparebank|HGSB Haugesund Sparebank|HEDER Heder Bank|HSPG Høland og Setskog Sparebank|JAREN Jæren Sparebank|MELG Melhus Sparebank|PARB Pareto Bank|ROGS Rogaland Sparebank|SKUE Skue Sparebank|SOGN Sogn Sparebank|MORG Sparebanken Møre|SBNOR Sparebanken Norge|SPOG Sparebanken Øst|SNOR SpareBank 1 Nordmøre|SPOL SpareBank 1 Østlandet|HELG SpareBank 1 Helgeland|NONG SpareBank 1 Nord-Norge|RING SpareBank 1 Ringerike|SOAG SpareBank 1 Østfold Akershus|TRSB Trøndelag Sparebank|VVL Voss Veksel og Landmandsbank
Oljeservice|AHTS AHTS Group|AKAST Akastor|ARCH Archer|BORR Borr Drilling|BWO BW Offshore|COSH Constellation Oil|EIOF Eidesvik Offshore|HAVI Havila Shipping|MORLD Moreld|NOL Northern Ocean|OTL Odfjell Technology|PLSV Paratus Energy Services|PRS Prosafe|REACH Reach Subsea|ENH SED Energy Holding|STECH Soiltech|SOMA Solstad Maritime
Energi|BWE BW Energy|IOX Interoil Exploration|OKEA OKEA|PEN Panoro Energy|PSE Petrolia|PNOR PetroNor E&P|QEC Questerre Energy
Shipping|CAPT Capital Tankers|CMBTO CMB.TECH|HSHP Himalaya Shipping|JIN Jinhui Shipping|KCC Klaveness Combination Carriers|MPCC MPC Container Ships|ODFB Odfjell B|OET Okeanis Eco Tankers|SNI Stolt-Nielsen|WWI Wilh. Wilhelmsen A|WWIB Wilh. Wilhelmsen B
Fornybar|CADLR Cadeler|CDLR Cadeler|CAPSL Capsol Technologies|CAVEN Cavendish Hydrogen|CLOUD Cloudberry Clean Energy|HPUR Hexagon Purus|IWS Integrated Wind Solutions|MGN Magnora|NEL Nel ASA|OTOVO Otovo|SCATC Scatec
Sjømat|SALME Salmon Evolution
Teknologi og telekom|APR Appear ASA|ARR Arribatec Group|ELABS Elliptic Laboratories|ENSU Ensurge Micropower|IDEX IDEX Biometrics|ITERA Itera|LINK Link Mobility|NAPA Napatech|NORBT Norbit|OTEC Otello Corporation|PEXIP Pexip Holding|PLT poLight|SMOP Smartoptics Group|SWON SoftwareOne|STRO StrongPoint|TECH Techstep|VEND Vend Marketplaces|WSTEP Webstep|ZAP Zaptec
Forbruk og eiendom|BOHUS Bohus|DELIA Dellia Group|EPR Europris|GYL Gyldendal|KID Kid ASA|KOMPL Komplett ASA|NAS Norwegian Air Shuttle|OUTLT Outlet Group|POL Polaris Media|PUBLI PPI Public Property|SBO Selvaag Bolig
Helse|AZT ArcticZymes Technologies|CRNA Circio Holding|CONTX ContextVision|GENT Gentian Diagnostics|HBC Hofseth BioCare|LIFE Lifecare|MEDI Medistim|NAVA Navamedic|NYKD Nykode Therapeutics|ONCIN Oncoinvent|PHO Photocure|TRMED Thor Medical|VISTN Vistin Pharma|ZLNA Zelluna
Industri og materialer|AGLX Agilyx|AQUA Aqualis|AFK Arendals Fossekompani|BEWI BEWI|BOR Borgestad|BRG Borregaard|ELO Elopak|ENDUR Endúr|ENVIP Envipco Holding|EQVA EQVA|DFENS Fjord Defence Group|GENO General Oceans|GOD Goodtech|HEX Hexagon Composites|KOA Kongsberg Automotive|KMAR Kongsberg Maritime|NKR Nekkar|NOM Nordic Mining|NSKOG Norske Skog|NRC NRC Group|SCANA Scana|SNTIA Sentia|TEKNA Tekna Holding|VOW Vow ASA
Øvrige|BINT Bevest|BONHR Bonheur|HERMA Hermana Holding|SDSD S.D. Standard ETC|SAGA Saga Pure|VOIM Voim
""")
