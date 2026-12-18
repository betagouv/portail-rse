from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from django.conf import settings
from django.core.exceptions import ValidationError
from stdnum.ch import uid
from stdnum.eu import vat
from stdnum.fr import siren
from stdnum.ma import ice

# Code officiel géographique 2026 (liste des pays et territoires étrangers)
# https://www.insee.fr/fr/information/8740222
# https://www.insee.fr/fr/statistiques/fichier/8740222/v_pays_territoire_2026.csv

CODES_PAYS_ETRANGER_SIRENE = {
    # Europe
    99160: "ALAND",
    99125: "ALBANIE",
    99109: "ALLEMAGNE",
    99130: "ANDORRE",
    99110: "AUTRICHE",
    99131: "BELGIQUE",
    99148: "BIELORUSSIE",
    99118: "BOSNIE-HERZEGOVINE",
    99111: "BULGARIE",
    99119: "CROATIE",
    99101: "DANEMARK",
    99161: "DEPENDANCES DE LA COURONNE BRITANNIQUE",
    99134: "ESPAGNE",
    99106: "ESTONIE",
    99158: "FEROE",
    99105: "FINLANDE",
    99100: "FRANCE",
    99126: "GRECE",
    99112: "HONGRIE",
    99162: "ILE DES FAISANS",
    99136: "IRLANDE",
    99102: "ISLANDE",
    99127: "ITALIE",
    99157: "KOSOVO",
    99107: "LETTONIE",
    99113: "LIECHTENSTEIN",
    99108: "LITUANIE",
    99137: "LUXEMBOURG",
    99156: "MACEDOINE DU NORD",
    99144: "MALTE",
    99151: "MOLDAVIE",
    99138: "MONACO",
    99120: "MONTENEGRO",
    99103: "NORVEGE",
    99135: "PAYS-BAS",
    99122: "POLOGNE",
    99139: "PORTUGAL",
    99114: "ROUMANIE",
    99132: "ROYAUME-UNI",
    99123: "RUSSIE",
    99128: "SAINT-MARIN",
    99121: "SERBIE",
    99117: "SLOVAQUIE",
    99145: "SLOVENIE",
    99104: "SUEDE",
    99140: "SUISSE",
    99116: "TCHEQUIE",
    99133: "TERRITOIRES BRITANNIQUES EN MEDITERRANEE",
    99159: "TERRITOIRES NORVEGIENS EN ATLANTIQUE NORD",
    99155: "UKRAINE",
    99129: "VATICAN",
    # Asie
    99212: "AFGHANISTAN",
    99201: "ARABIE SAOUDITE",
    99252: "ARMENIE",
    99253: "AZERBAIDJAN",
    99249: "BAHREIN",
    99246: "BANGLADESH",
    99214: "BHOUTAN",
    99224: "BIRMANIE",
    99225: "BRUNEI",
    99234: "CAMBODGE",
    99216: "CHINE",
    99254: "CHYPRE",
    99238: "COREE DU NORD",
    99239: "COREE DU SUD",
    99247: "EMIRATS ARABES UNIS",
    99255: "GEORGIE",
    99230: "HONG KONG",
    99223: "INDE",
    99231: "INDONESIE",
    99203: "IRAK",
    99204: "IRAN",
    99207: "ISRAEL",
    99217: "JAPON",
    99222: "JORDANIE",
    99256: "KAZAKHSTAN",
    99257: "KIRGHIZSTAN",
    99240: "KOWEIT",
    99241: "LAOS",
    99205: "LIBAN",
    99232: "MACAO",
    99227: "MALAISIE",
    99229: "MALDIVES",
    99242: "MONGOLIE",
    99215: "NEPAL",
    99250: "OMAN",
    99258: "OUZBEKISTAN",
    99213: "PAKISTAN",
    99261: "PALESTINE",
    99220: "PHILIPPINES",
    99248: "QATAR",
    99226: "SINGAPOUR",
    99235: "SRI LANKA",
    99206: "SYRIE",
    99259: "TADJIKISTAN",
    99236: "TAIWAN",
    99265: "TERRITOIRES AUSTRALIENS DE L'OCEAN INDIEN",
    99219: "THAILANDE",
    99262: "TIMOR ORIENTAL",
    99260: "TURKMENISTAN",
    99208: "TURQUIE",
    99243: "VIETNAM",
    99251: "YEMEN",
    # Afrique
    99303: "AFRIQUE DU SUD",
    99352: "ALGERIE",
    99395: "ANGOLA",
    99327: "BENIN",
    99347: "BOTSWANA",
    99331: "BURKINA",
    99321: "BURUNDI",
    99322: "CAMEROUN",
    99396: "CAP-VERT",
    99323: "CENTRAFRIQUE",
    99397: "COMORES",
    99324: "CONGO",
    99326: "COTE D'IVOIRE",
    99399: "DJIBOUTI",
    99301: "EGYPTE",
    99317: "ERYTHREE",
    99315: "ETHIOPIE",
    99328: "GABON",
    99304: "GAMBIE",
    99329: "GHANA",
    99330: "GUINEE",
    99314: "GUINEE EQUATORIALE",
    99392: "GUINEE-BISSAO",
    99332: "KENYA",
    99348: "LESOTHO",
    99302: "LIBERIA",
    99316: "LIBYE",
    99333: "MADAGASCAR",
    99334: "MALAWI",
    99335: "MALI",
    99350: "MAROC",
    99390: "MAURICE",
    99336: "MAURITANIE",
    99393: "MOZAMBIQUE",
    99311: "NAMIBIE",
    99337: "NIGER",
    99338: "NIGERIA",
    99339: "OUGANDA",
    99312: "REPUBLIQUE DEMOCRATIQUE DU CONGO",
    99340: "RWANDA",
    99389: "SAHARA OCCIDENTAL",
    99394: "SAO TOME-ET-PRINCIPE",
    99341: "SENEGAL",
    99398: "SEYCHELLES",
    99342: "SIERRA LEONE",
    99318: "SOMALIE",
    99343: "SOUDAN",
    99349: "SOUDAN DU SUD",
    99391: "SWAZILAND",
    99309: "TANZANIE",
    99344: "TCHAD",
    99363: "TERRES AUSTRALES NORVEGIENNES",
    99308: "TERRITOIRE BRITANNIQUE DE L'OCEAN INDIEN",
    99306: "TERRITOIRES BRITANNIQUES DE L'OCEAN ATLANTIQUE",
    99313: "TERRITOIRES ESPAGNOLS EN AFRIQUE DU NORD",
    99319: "TERRITOIRES PORTUGAIS DE L'OCEAN ATLANTIQUE",
    99345: "TOGO",
    99351: "TUNISIE",
    99346: "ZAMBIE",
    99310: "ZIMBABWE",
    # Amérique
    99441: "ANTIGUA-ET-BARBUDA",
    99415: "ARGENTINE",
    99431: "ARUBA",
    99436: "BAHAMAS",
    99434: "BARBADE",
    99429: "BELIZE",
    99418: "BOLIVIE",
    99443: "BONAIRE, SAINT-EUSTACHE, SABA",
    99416: "BRESIL",
    99401: "CANADA",
    99417: "CHILI",
    99419: "COLOMBIE",
    99406: "COSTA RICA",
    99407: "CUBA",
    99444: "CURACAO",
    99438: "DOMINIQUE",
    99420: "EQUATEUR",
    99404: "ETATS-UNIS",
    99435: "GRENADE",
    99430: "GROENLAND",
    99409: "GUATEMALA",
    99428: "GUYANA",
    99410: "HAITI",
    99411: "HONDURAS",
    99426: "JAMAIQUE",
    99405: "MEXIQUE",
    99412: "NICARAGUA",
    99413: "PANAMA",
    99421: "PARAGUAY",
    99422: "PEROU",
    99408: "REPUBLIQUE DOMINICAINE",
    99442: "SAINT-CHRISTOPHE-ET-NIEVES",
    99445: "SAINT-MARTIN (PARTIE NEERLANDAISE)",
    99440: "SAINT-VINCENT-ET-LES-GRENADINES",
    99439: "SAINTE-LUCIE",
    99414: "SALVADOR",
    99437: "SURINAME",
    99446: "TERRITOIRE ANTARCTIQUE ARGENTIN",
    99447: "TERRITOIRE ANTARCTIQUE CHILIEN",
    99427: "TERRITOIRES BRITANNIQUES DANS L'OCEAN ATLANTIQUE SUD",
    99425: "TERRITOIRES BRITANNIQUES DANS LES ANTILLES ET BERMUDES",
    99432: "TERRITOIRES DES ETATS-UNIS EN AMERIQUE",
    99433: "TRINITE-ET-TOBAGO",
    99423: "URUGUAY",
    99424: "VENEZUELA",
    # Océanie
    99501: "AUSTRALIE",
    99520: "COOK",
    99508: "FIDJI",
    99513: "KIRIBATI",
    99515: "MARSHALL",
    99516: "MICRONESIE",
    99507: "NAURU",
    99521: "NIUE",
    99502: "NOUVELLE-ZELANDE",
    99517: "PALAOS",
    99510: "PAPOUASIE-NOUVELLE-GUINEE",
    99503: "PITCAIRN",
    99512: "SALOMON",
    99506: "SAMOA",
    99522: "TERRITOIRES DE L'AUSTRALIE EN OCEANIE",
    99519: "TERRITOIRES DE LA NOUVELLE-ZELANDE",
    99505: "TERRITOIRES DES ETATS-UNIS EN OCEANIE",
    99509: "TONGA",
    99511: "TUVALU",
    99514: "VANUATU",
    # Antarctique
    99699: "ANTARCTIQUE",
}

# (code alpha 3, nom du pays)
# basé sur https://fr.wikipedia.org/wiki/ISO_3166-1
CODES_PAYS_ISO_3166_1 = {
    "AFG": "AFGHANISTAN",
    "ZAF": "AFRIQUE DU SUD",
    "ALA": "ÅLAND, ÎLES",
    "ALB": "ALBANIE",
    "DZA": "ALGÉRIE",
    "DEU": "ALLEMAGNE",
    "AND": "ANDORRE",
    "AGO": "ANGOLA",
    "AIA": "ANGUILLA",
    "ATA": "ANTARCTIQUE",
    "ATG": "ANTIGUA-ET-BARBUDA",
    "SAU": "ARABIE SAOUDITE",
    "ARG": "ARGENTINE",
    "ARM": "ARMÉNIE",
    "ABW": "ARUBA",
    "AUS": "AUSTRALIE",
    "AUT": "AUTRICHE",
    "AZE": "AZERBAÏDJAN",
    "BHS": "BAHAMAS",
    "BHR": "BAHREÏN",
    "BGD": "BANGLADESH",
    "BRB": "BARBADE",
    "BLR": "BÉLARUS",
    "BEL": "BELGIQUE",
    "BLZ": "BELIZE",
    "BEN": "BÉNIN",
    "BMU": "BERMUDES",
    "BTN": "BHOUTAN",
    "BOL": "BOLIVIE, ÉTAT PLURINATIONAL DE",
    "BES": "BONAIRE, SAINT-EUSTACHE ET SABA",
    "BIH": "BOSNIE-HERZÉGOVINE",
    "BWA": "BOTSWANA",
    "BVT": "BOUVET, ÎLE",
    "BRA": "BRÉSIL",
    "BRN": "BRUNÉI DARUSSALAM",
    "BGR": "BULGARIE",
    "BFA": "BURKINA FASO",
    "BDI": "BURUNDI",
    "CYM": "CAÏMANES, ÎLES",
    "KHM": "CAMBODGE",
    "CMR": "CAMEROUN",
    "CAN": "CANADA",
    "CPV": "CABO VERDE",
    "CAF": "CENTRAFRICAINE, RÉPUBLIQUE",
    "CHL": "CHILI",
    "CHN": "CHINE",
    "CXR": "CHRISTMAS, ÎLE",
    "CYP": "CHYPRE",
    "CCK": "COCOS (KEELING), ÎLES",
    "COL": "COLOMBIE",
    "COM": "COMORES",
    "COG": "CONGO",
    "COD": "CONGO, RÉPUBLIQUE DÉMOCRATIQUE DU",
    "COK": "COOK, ÎLES",
    "KOR": "CORÉE, RÉPUBLIQUE DE",
    "PRK": "CORÉE, RÉPUBLIQUE POPULAIRE DÉMOCRATIQUE DE",
    "CRI": "COSTA RICA",
    "CIV": "CÔTE D’IVOIRE",
    "HRV": "CROATIE",
    "CUB": "CUBA",
    "CUW": "CURAÇAO",
    "DNK": "DANEMARK",
    "DJI": "DJIBOUTI",
    "DOM": "DOMINICAINE, RÉPUBLIQUE",
    "DMA": "DOMINIQUE",
    "EGY": "ÉGYPTE",
    "ARE": "ÉMIRATS ARABES UNIS",
    "ECU": "ÉQUATEUR",
    "ERI": "ÉRYTHRÉE",
    "ESP": "ESPAGNE",
    "EST": "ESTONIE",
    "USA": "ÉTATS-UNIS",
    "ETH": "ÉTHIOPIE",
    "FLK": "FALKLAND, ÎLES (MALVINAS)",
    "FRO": "FÉROÉ, ÎLES",
    "FJI": "FIDJI",
    "FIN": "FINLANDE",
    "FRA": "FRANCE",
    "GAB": "GABON",
    "GMB": "GAMBIE",
    "GEO": "GÉORGIE",
    "SGS": "GÉORGIE DU SUD ET LES ÎLES SANDWICH DU SUD",
    "GHA": "GHANA",
    "GIB": "GIBRALTAR",
    "GRC": "GRÈCE",
    "GRD": "GRENADE",
    "GRL": "GROENLAND",
    "GLP": "GUADELOUPE",
    "GUM": "GUAM",
    "GTM": "GUATEMALA",
    "GGY": "GUERNESEY",
    "GIN": "GUINÉE",
    "GNB": "GUINÉE-BISSAU",
    "GNQ": "GUINÉE ÉQUATORIALE",
    "GUY": "GUYANA",
    "GUF": "GUYANE FRANÇAISE",
    "HTI": "HAÏTI",
    "HMD": "HEARD ET MACDONALD, ÎLES",
    "HND": "HONDURAS",
    "HKG": "HONG KONG",
    "HUN": "HONGRIE",
    "UMI": "ÎLES MINEURES ÉLOIGNÉES DES ÉTATS-UNIS",
    "IND": "INDE",
    "IDN": "INDONÉSIE",
    "IRN": "IRAN, RÉPUBLIQUE ISLAMIQUE D’",
    "IRQ": "IRAK",
    "IRL": "IRLANDE",
    "ISL": "ISLANDE",
    "ISR": "ISRAËL",
    "ITA": "ITALIE",
    "JAM": "JAMAÏQUE",
    "JPN": "JAPON",
    "JEY": "JERSEY",
    "JOR": "JORDANIE",
    "KAZ": "KAZAKHSTAN",
    "KEN": "KENYA",
    "KGZ": "KIRGHIZISTAN",
    "KIR": "KIRIBATI",
    "KWT": "KOWEÏT",
    "LAO": "LAO, RÉPUBLIQUE DÉMOCRATIQUE POPULAIRE",
    "LSO": "LESOTHO",
    "LVA": "LETTONIE",
    "LBN": "LIBAN",
    "LBR": "LIBÉRIA",
    "LBY": "LIBYE",
    "LIE": "LIECHTENSTEIN",
    "LTU": "LITUANIE",
    "LUX": "LUXEMBOURG",
    "MAC": "MACAO",
    "MKD": "MACÉDOINE DU NORD",
    "MDG": "MADAGASCAR",
    "MYS": "MALAISIE",
    "MWI": "MALAWI",
    "MDV": "MALDIVES",
    "MLI": "MALI",
    "MLT": "MALTE",
    "IMN": "MAN, ÎLE DE",
    "MNP": "MARIANNES DU NORD, ÎLES",
    "MAR": "MAROC",
    "MHL": "MARSHALL, ÎLES",
    "MTQ": "MARTINIQUE",
    "MUS": "MAURICE",
    "MRT": "MAURITANIE",
    "MYT": "MAYOTTE",
    "MEX": "MEXIQUE",
    "FSM": "MICRONÉSIE, ÉTATS FÉDÉRÉS DE",
    "MDA": "MOLDAVIE",
    "MCO": "MONACO",
    "MNG": "MONGOLIE",
    "MNE": "MONTÉNÉGRO",
    "MSR": "MONTSERRAT",
    "MOZ": "MOZAMBIQUE",
    "MMR": "MYANMAR",
    "NAM": "NAMIBIE",
    "NRU": "NAURU",
    "NPL": "NÉPA",
    "NIC": "NICARAGUA",
    "NER": "NIGER",
    "NGA": "NIGÉRIA",
    "NIU": "NIUÉ",
    "NFK": "NORFOLK, ÎLE",
    "NOR": "NORVÈGE",
    "NCL": "NOUVELLE-CALÉDONIE",
    "NZL": "NOUVELLE-ZÉLANDE",
    "IOT": "OCÉAN INDIEN, TERRITOIRE BRITANNIQUE DE L'",
    "OMN": "OMAN",
    "UGA": "OUGANDA",
    "UZB": "OUZBÉKISTAN",
    "PAK": "PAKISTAN",
    "PLW": "PALAOS",
    "PSE": "ÉTAT DE PALESTINE",
    "PAN": "PANAMA",
    "PNG": "PAPOUASIE-NOUVELLE-GUINÉE",
    "PRY": "PARAGUAY",
    "NLD": "PAYS-BAS",
    "PER": "PÉROU",
    "PHL": "PHILIPPINES",
    "PCN": "PITCAIRN",
    "POL": "POLOGNE",
    "PYF": "POLYNÉSIE FRANÇAISE",
    "PRI": "PORTO RICO",
    "PRT": "PORTUGAL",
    "QAT": "QATAR",
    "REU": "RÉUNION",
    "ROU": "ROUMANIE",
    "GBR": "ROYAUME-UNI",
    "RUS": "RUSSIE, FÉDÉRATION DE",
    "RWA": "RWANDA",
    "ESH": "SAHARA OCCIDENTAL",
    "BLM": "SAINT-BARTHÉLEMY",
    "KNA": "SAINT-KITTS-ET-NEVIS",
    "SMR": "SAINT-MARIN",
    "MAF": "SAINT-MARTIN (PARTIE FRANÇAISE)",
    "SXM": "SAINT-MARTIN (PARTIE NÉERLANDAISE)",
    "SPM": "SAINT-PIERRE-ET-MIQUELON",
    "VAT": "SAINT-SIÈGE (ÉTAT DE LA CITÉ DU VATICAN)",
    "VCT": "SAINT-VINCENT-ET-LES-GRENADINES",
    "SHN": "SAINTE-HÉLÈNE, ASCENSION ET TRISTAN DA CUNHA",
    "LCA": "SAINTE-LUCIE",
    "SLB": "SALOMON, ÎLES",
    "SLV": "SALVADOR, EL",
    "WSM": "SAMOA",
    "ASM": "SAMOA AMÉRICAINES",
    "STP": "SAO TOMÉ-ET-PRINCIPE",
    "SEN": "SÉNÉGAL",
    "SRB": "SERBIE",
    "SYC": "SEYCHELLES",
    "SLE": "SIERRA LEONE",
    "SGP": "SINGAPOUR",
    "SVK": "SLOVAQUIE",
    "SVN": "SLOVÉNIE",
    "SOM": "SOMALIE",
    "SDN": "SOUDAN",
    "SSD": "SOUDAN DU SUD",
    "LKA": "SRI LANKA",
    "SWE": "SUÈDE",
    "CHE": "SUISSE",
    "SUR": "SURINAME",
    "SJM": "SVALBARD ET ÎLE JAN MAYEN",
    "SWZ": "ESWATINI",
    "SYR": "SYRIENNE, RÉPUBLIQUE ARABE",
    "TJK": "TADJIKISTAN",
    "TWN": "TAÏWAN",
    "TZA": "TANZANIE, RÉPUBLIQUE UNIE DE",
    "TCD": "TCHAD",
    "CZE": "TCHÉQUIE",
    "ATF": "TERRES AUSTRALES FRANÇAISES",
    "THA": "THAÏLANDE",
    "TLS": "TIMOR-LESTE",
    "TGO": "TOGO",
    "TKL": "TOKELAU",
    "TON": "TONGA",
    "TTO": "TRINITÉ-ET-TOBAGO",
    "TUN": "TUNISIE",
    "TKM": "TURKMÉNISTAN",
    "TCA": "TURKS ET CAÏQUES, ÎLES",
    "TUR": "TÜRKİYE",
    "TUV": "TUVALU",
    "UKR": "UKRAINE",
    "URY": "URUGUAY",
    "VUT": "VANUATU",
    "VEN": "VENEZUELA, RÉPUBLIQUE BOLIVARIENNE DU",
    "VGB": "VIERGES BRITANNIQUES, ÎLES",
    "VIR": "VIERGES DES ÉTATS-UNIS, ÎLES",
    "VNM": "VIET NAM",
    "WLF": "WALLIS-ET-FUTUNA",
    "YEM": "YÉMEN",
    "ZMB": "ZAMBIE",
    "ZWE": "ZIMBABWE",
}

# codes alpha 3 des 27 États membres de l'Union européenne
# et le préfixe de leur numéro de TVA intracommunautaire correspondant
CODES_PAYS_UNION_EUROPEENNE = {
    "DEU": "DE",  # Allemagne
    "AUT": "AT",  # Autriche
    "BEL": "BE",  # Belgique
    "BGR": "BG",  # Bulgarie
    "CYP": "CY",  # Chypre
    "HRV": "HR",  # Croatie
    "DNK": "DK",  # Danemark
    "ESP": "ES",  # Espagne
    "EST": "EE",  # Estonie
    "FIN": "FI",  # Finlande
    "FRA": "FR",  # France
    "GRC": "EL",  # Grèce
    "HUN": "HU",  # Hongrie
    "IRL": "IE",  # Irlande
    "ITA": "IT",  # Italie
    "LVA": "LV",  # Lettonie
    "LTU": "LT",  # Lituanie
    "LUX": "LU",  # Luxembourg
    "MLT": "MT",  # Malte
    "NLD": "NL",  # Pays-Bas
    "POL": "PL",  # Pologne
    "PRT": "PT",  # Portugal
    "CZE": "CZ",  # Tchéquie
    "ROU": "RO",  # Roumanie
    "SVK": "SK",  # Slovaquie
    "SVN": "SI",  # Slovénie
    "SWE": "SE",  # Suède
}

CODE_PAYS_FRANCE = "FRA"
CODE_PAYS_MAROC = "MAR"
CODE_PAYS_SUISSE = "CHE"


def _valide_siren(identifiant):
    """Renvoie le SIREN sous forme compacte ou lève une ValidationError"""
    if identifiant == settings.SIREN_ENTREPRISE_TEST:
        return identifiant
    if not siren.is_valid(identifiant):
        raise ValidationError("Le siren est incorrect")
    return siren.compact(identifiant)


def _valide_tva(prefixe, identifiant):
    """Renvoie le numéro de TVA sous forme compacte ou lève une ValidationError"""
    if not identifiant.upper().startswith(prefixe):
        raise ValidationError(
            f"Le numéro de TVA intracommunautaire doit commencer par {prefixe}."
        )
    if not vat.is_valid(identifiant):
        raise ValidationError("Le numéro de TVA intracommunautaire est invalide.")
    return vat.compact(identifiant)


def _valide_ice(identifiant):
    """Renvoie l'ICE sous forme compacte ou lève une ValidationError"""
    if not ice.is_valid(identifiant):
        raise ValidationError("Le numéro ICE est invalide.")
    return ice.compact(identifiant)


def _valide_ide(identifiant):
    """Renvoie l'IDE (UID) suisse sous forme compacte ou lève une ValidationError"""
    if not uid.is_valid(identifiant):
        raise ValidationError("Le numéro IDE est invalide.")
    return uid.compact(identifiant)


@dataclass(frozen=True)
class Pays:
    code: str
    libelle_identifiant: str
    libelle_identifiant_formulaire: str
    valide_identifiant: Callable[[str], str]

    @property
    def nom(self):
        return CODES_PAYS_ISO_3166_1[self.code]


PAYS_DISPONIBLES = {
    pays.code: pays
    for pays in [
        Pays(CODE_PAYS_FRANCE, "SIREN", "SIREN", _valide_siren),
        *(
            Pays(
                code,
                "TVA intracommunautaire",
                "Numéro de TVA intracommunautaire",
                partial(_valide_tva, prefixe),
            )
            for code, prefixe in CODES_PAYS_UNION_EUROPEENNE.items()
            if code != CODE_PAYS_FRANCE
        ),
        Pays(CODE_PAYS_MAROC, "ICE", "ICE", _valide_ice),
        Pays(CODE_PAYS_SUISSE, "IDE", "IDE (UID)", _valide_ide),
    ]
}

CHOIX_PAYS_DISPONIBLES = [
    (code, nom)
    for code, nom in CODES_PAYS_ISO_3166_1.items()
    if code in PAYS_DISPONIBLES
]
