import copy

from pptx.dml.color import RGBColor
from pptx.enum.shapes import PP_PLACEHOLDER
from pptx.enum.text import MSO_ANCHOR
from pptx.enum.text import PP_ALIGN
from pptx.util import Pt

from utils.pays import CODES_PAYS_ISO_3166_1
from utils.pptx import find_shape
from utils.pptx import find_slide
from utils.pptx import find_slide_index
from utils.pptx import remove_shape
from utils.pptx import remove_slide
from vsme.export_xlsx import formate_valeur as formate_valeur_xlsx
from vsme.forms.vsme import THEMATIQUES_DURABILITE
from vsme.models import ExigenceDePublication
from vsme.models import EXIGENCES_DE_PUBLICATION
from vsme.models import schema_existe


def export_rapport_vsme(rapport_vsme, presentation):
    indicateurs = [
        indicateur
        for indicateur in rapport_vsme.indicateurs.all()
        if schema_existe(indicateur.schema_id)
    ]
    export_couverture(rapport_vsme, presentation)
    export_pied_de_page(rapport_vsme, presentation)
    export_sommaire(rapport_vsme, presentation)
    export_indicateurs(indicateurs, presentation)
    supprime_diapos_inutiles(indicateurs, rapport_vsme, presentation)


def export_couverture(rapport_vsme, presentation):
    shapes = find_slide(presentation, "couverture").shapes
    shape_titre = find_shape(shapes, "ZoneTexte 9")

    # vide les titres
    for run in shape_titre.text_frame.paragraphs[0].runs:
        run.text = ""
    for run in shape_titre.text_frame.paragraphs[1].runs:
        run.text = ""

    # avant de les remplir
    shape_titre.text_frame.paragraphs[0].runs[
        0
    ].text = rapport_vsme.entreprise.denomination
    shape_titre.text_frame.paragraphs[1].runs[
        0
    ].text = f"Rapport VS {rapport_vsme.annee}"


def export_pied_de_page(rapport_vsme, presentation):
    texte = f"{rapport_vsme.entreprise.denomination} - Rapport VS {rapport_vsme.annee}"
    for diapo in presentation.slides:
        for shape in diapo.placeholders:
            if shape.placeholder_format.type == PP_PLACEHOLDER.FOOTER:
                premier_run, *autres_runs = shape.text_frame.paragraphs[0].runs
                premier_run.text = texte
                for run in autres_runs:
                    run.text = ""


def export_sommaire(rapport_vsme, presentation):
    if rapport_vsme.choix_module == "base":
        _remove_shapes_from_slide(
            presentation,
            "sommaire",
            ("22", "23", "39", "40", "47", "48", "49", "54", "55"),
        )
        _remove_shapes_from_slide(presentation, "information-generale", ("22", "23"))
        _remove_shapes_from_slide(presentation, "environnement", ("31", "32"))
        _remove_shapes_from_slide(presentation, "social", ("10", "11", "12"))
        _remove_shapes_from_slide(presentation, "gouvernance", ("17", "18"))


def _remove_shapes_from_slide(presentation, slide_num, shape_nums):
    shapes = find_slide(presentation, slide_num).shapes
    for num_shape in shape_nums:
        shape = find_shape(shapes, f"Round Same-side Corner of Rectangle {num_shape}")
        remove_shape(shape)


def supprime_diapos_inutiles(indicateurs, rapport_vsme, presentation):
    diapos_a_supprimer = (
        selectionne_diapos_non_pertinents(indicateurs)
        | selectionne_diapos_non_applicables(rapport_vsme)
        | selectionne_diapos_modules_complets(rapport_vsme)
    )
    index_diapos_a_supprimer = (
        find_slide_index(presentation, index) for index in diapos_a_supprimer
    )
    for index_diapo in sorted(index_diapos_a_supprimer, reverse=True):
        remove_slide(presentation, index_diapo)


def selectionne_diapos_non_pertinents(indicateurs):
    diapos_a_supprimer = set()
    for indicateur in indicateurs:
        for champ in indicateur.schema["champs"]:
            if "export_pptx" not in champ:
                continue
            export_pptx = champ["export_pptx"]
            if "diapo_non_pertinent" not in export_pptx:
                continue
            if indicateur.est_non_pertinent:
                if "diapo" in export_pptx:
                    diapos_a_supprimer.add(export_pptx["diapo"])
                else:  # multidiapo
                    for multidiapo in export_pptx["multidiapos"]:
                        diapos_a_supprimer.add(multidiapo["diapo"])
            else:
                diapos_a_supprimer.add(export_pptx["diapo_non_pertinent"])
    return diapos_a_supprimer


def selectionne_diapos_non_applicables(rapport_vsme):
    diapos_a_supprimer = set()
    diapos_a_garder = set()

    tous_les_indicateur_schema_ids = [
        schema_id
        for exigence in EXIGENCES_DE_PUBLICATION.values()
        for schema_id in exigence.indicateur_schema_ids()
    ]

    for indicateur_schema_id in tous_les_indicateur_schema_ids:
        schema_exigence = ExigenceDePublication.par_indicateur_schema_id(
            indicateur_schema_id
        ).load_json_schema()
        schema_indicateur = schema_exigence[indicateur_schema_id]
        if rapport_vsme.indicateur_est_applicable(indicateur_schema_id)[0]:
            # supprimer les diapos non applicables (uniquement diapo_non_applicable)
            for champ in schema_indicateur["champs"]:
                if (
                    "export_pptx" in champ
                    and "diapo_non_applicable" in champ["export_pptx"]
                ):
                    diapo_a_supprimer = champ["export_pptx"]["diapo_non_applicable"]
                    diapos_a_supprimer.add(diapo_a_supprimer)
                elif "diapo" in champ.get("export_pptx", {}):
                    # la diapo peut être partagée avec un indicateur non applicable (ex : C5)
                    diapos_a_garder.add(champ["export_pptx"]["diapo"])
        else:
            # supprimer les diapos applicables (diapo et diapo_non_pertinent)
            for champ in schema_indicateur["champs"]:
                if (
                    "export_pptx" in champ
                    and "diapo_non_applicable" in champ["export_pptx"]
                ):
                    export_pptx = champ["export_pptx"]
                    if "diapo" in export_pptx:
                        diapos_a_supprimer.add(export_pptx["diapo"])
                    if "diapo_non_pertinent" in export_pptx and not (
                        "diapo_non_applicable" in export_pptx
                        and export_pptx["diapo_non_pertinent"]
                        == export_pptx["diapo_non_applicable"]
                    ):
                        diapos_a_supprimer.add(export_pptx["diapo_non_pertinent"])
                    for multidiapo in export_pptx.get("multidiapos", []):
                        diapos_a_supprimer.add(multidiapo["diapo"])

    return diapos_a_supprimer - diapos_a_garder


def selectionne_diapos_modules_complets(rapport_vsme):
    if rapport_vsme.choix_module == "complet":
        return set()
    diapos_a_supprimer = set()
    for code, exigence in EXIGENCES_DE_PUBLICATION.items():
        if not code.startswith("C"):
            continue
        schema = exigence.load_json_schema()
        for schema_indicateur in schema.values():
            for champ in schema_indicateur["champs"]:
                export_pptx = champ.get("export_pptx")
                if not export_pptx:
                    continue
                for type_diapo in (
                    "diapo",
                    "diapo_non_pertinent",
                    "diapo_non_applicable",
                ):
                    if type_diapo in export_pptx:
                        diapos_a_supprimer.add(export_pptx[type_diapo])
                for multidiapo in export_pptx.get("multidiapos", []):
                    diapos_a_supprimer.add(multidiapo["diapo"])
    return diapos_a_supprimer


def export_indicateurs(indicateurs, presentation):
    for indicateur in indicateurs:
        _export_indicateur(indicateur, presentation)


def _export_indicateur(indicateur, presentation):
    indicateur_data = indicateur.data
    for champ in indicateur.schema["champs"]:
        if "export_pptx" not in champ:
            continue
        export_pptx = champ["export_pptx"]
        if indicateur.est_non_pertinent:
            if "diapo_non_pertinent" in export_pptx:
                # une diapo dédiée existe. inutile de remplir
                continue

            # insère le texte de non pertinence si est coché par l'utilisateur
            # (le schéma peut ne plus le permettre depuis l'enregistrement)
            si_pertinent = indicateur.schema.get("si_pertinent", True)
            texte = "Non pertinent" if si_pertinent is True else si_pertinent
            _export_champ_monodiapo(
                {"type": "non_pertinent"}, texte, export_pptx, presentation
            )
        else:
            if champ["id"] not in indicateur_data:
                # la donnée a été enregistrée avant l'ajout du champ dans le schéma
                continue
            data = indicateur_data[champ["id"]]
            if champ["id"] in LIGNES_TABLEAUX_SPECIFIQUES:
                lignes = LIGNES_TABLEAUX_SPECIFIQUES[champ["id"]](indicateur)
                _export_lignes(lignes, export_pptx, presentation)
            elif "multidiapos" in export_pptx:
                _export_champ_multidiapos(champ, data, export_pptx, presentation)
            else:
                _export_champ_monodiapo(champ, data, export_pptx, presentation)


def _export_champ_multidiapos(champ, data, export_pptx, presentation):
    multidiapos = export_pptx["multidiapos"]
    lignes = champ["lignes"]
    if lignes == "THEMATIQUES_DURABILITE":
        label_to_id = {v: k for k, v in THEMATIQUES_DURABILITE.items()}
    else:
        label_to_id = {ligne["label"]: ligne["id"] for ligne in lignes}
    colonnes = champ["colonnes"]
    for diapo_info in multidiapos:
        diapo = find_slide(presentation, diapo_info["diapo"])
        shape = find_shape(diapo.shapes, diapo_info["shape"])
        if not shape:
            continue
        table = shape.table
        for row_index in range(1, len(table.rows)):
            label = table.cell(row_index, 0).text.strip()
            if label not in label_to_id:
                continue
            ligne_id = label_to_id[label]
            data_ligne = data[ligne_id]
            for index_colonne, schema_colonne in enumerate(colonnes):
                data_cellule = data_ligne.get(schema_colonne["id"])
                cell = table.cell(row_index, index_colonne + 1)
                cell.text = formate_valeur(data_cellule, schema_colonne)
                _applique_style_cellule(cell, data_cellule, schema_colonne)


def _export_champ_monodiapo(champ, data, export_pptx, presentation):
    numero_diapo = export_pptx["diapo"]
    diapo = find_slide(presentation, numero_diapo)
    nom_shape = export_pptx["shape"]
    shape = find_shape(diapo.shapes, nom_shape)
    if "cellule" in export_pptx or champ["type"] == "non_pertinent" and shape.has_table:
        cell = shape.table.cell(*export_pptx.get("cellule", (1, 0)))
        cell.text = formate_valeur(data, champ)
        _applique_style_cellule(cell, data, champ)
    else:
        _export_champ(champ, data, shape)


def _export_lignes(lignes, export_pptx, presentation):
    """Remplit un tableau dont les colonnes ne correspondent pas à celles du schéma"""
    diapo = find_slide(presentation, export_pptx["diapo"])
    table = find_shape(diapo.shapes, export_pptx["shape"]).table
    nombre_lignes_titre = export_pptx.get("nombre_lignes_titre", 1)
    _formate_hauteur_tableau(lignes, table, nombre_lignes_titre)
    for index_ligne, ligne in enumerate(lignes, start=nombre_lignes_titre):
        for index_colonne, texte in enumerate(ligne):
            cell = table.cell(index_ligne, index_colonne)
            cell.text = texte
            _applique_style_cellule(cell, texte, {"type": "texte"})


def _champ(indicateur, champ_id):
    return next(c for c in indicateur.schema["champs"] if c["id"] == champ_id)


def _lignes_omission_informations(indicateur):
    omissions = indicateur.data.get("omission_informations") or []
    utilisations = indicateur.data.get("utilisation_omission_informations") or []
    champ = _champ(indicateur, "omission_informations")
    return [
        [
            formate_valeur(code, champ) if code in codes else "-"
            for codes in (omissions, utilisations)
        ]
        for code in dict.fromkeys(omissions + utilisations)
    ]


def _lignes_combustibles(indicateur):
    lignes = []
    for champ_id in (
        "consommation_energie_par_combustible",
        "consommation_energie_autres_combustibles",
    ):
        colonnes = {
            colonne["id"]: colonne
            for colonne in _champ(indicateur, champ_id)["colonnes"]
        }
        for combustible in indicateur.data.get(champ_id) or []:
            if not combustible:
                continue
            textes = {
                id: formate_valeur(valeur, colonnes[id])
                for id, valeur in combustible.items()
                if id in colonnes and valeur not in (None, "")
            }
            if "quantite" in textes:
                # le gabarit n'a pas de colonne pour l'unité
                unite = combustible.get("unite") or ""
                textes["quantite"] = f"{textes['quantite']} {unite}".strip()
            lignes.append(
                [
                    textes.get(id, "-")
                    for id in (
                        "type_combustible",
                        "etat_chimique",
                        "etat_renouvelabilite",
                        "densite",
                        "NCV",
                        "quantite",
                        "energie",
                    )
                ]
            )
    return lignes


def _lignes_sites_zones_sensibles(indicateur):
    indicateur_sites = indicateur.rapport_vsme.indicateurs.filter(
        schema_id="B1-24-e-vii"
    ).first()
    sites = indicateur_sites.data.get("sites", []) if indicateur_sites else []
    sites_par_id = {site["id_site"]: site for site in sites if site}
    lignes = []
    for zone in indicateur.data["sites_zones_sensibles"]:
        if not zone:
            continue
        site = sites_par_id.get(zone["id_site"], {})
        match zone["dans_zone_sensible"], zone["proximite_zone_sensible"]:
            case True, True:
                specificite = "À l'intérieur et à proximité"
            case True, _:
                specificite = "À l'intérieur"
            case _, True:
                specificite = "À proximité"
            case _:
                specificite = "-"
        lignes.append(
            [
                CODES_PAYS_ISO_3166_1.get(site.get("pays"), "-"),
                site.get("nom_site", "-"),
                zone.get("nom_zone_sensible") or "-",
                specificite,
            ]
        )
    return lignes


LIGNES_TABLEAUX_SPECIFIQUES = {
    "omission_informations": _lignes_omission_informations,
    "consommation_energie_par_combustible": _lignes_combustibles,
    "sites_zones_sensibles": _lignes_sites_zones_sensibles,
}


def _export_champ(champ, data, shape):
    type_indicateur = champ["type"]
    match type_indicateur:
        case "choix_multiple":
            _export_choix_multiple(champ, data, shape)
        case "tableau":
            _export_tableau(champ, data, shape)
        case "tableau_lignes_fixes":
            _export_tableau_lignes_fixes(champ, data, shape)
        case _:
            _export_simple(champ, data, shape)


def _export_simple(champ, data, shape):
    valeur = formate_valeur(data, champ)
    paragraphe_a_remplir = None
    for paragraphe in shape.text_frame.paragraphs:
        if paragraphe.runs:
            paragraphe_a_remplir = paragraphe
    paragraphe_a_remplir.runs[0].text = valeur


def _export_choix_multiple(champ, data, shape):
    valeurs = (formate_valeur(valeur, champ) for valeur in data)
    shape.text_frame.paragraphs[1].runs[0].text = ", ".join(valeurs)


def formate_valeur(valeur, champ):
    match champ["type"]:
        case "nombre_entier" | "nombre_decimal" | "auto_id":
            if isinstance(valeur, str):
                # certains champs calculés peuvent renvoyer des str dans certaines circonstances, notamment la chaîne "n/a"
                return valeur
            if "unité" in champ:
                unite = champ["unité"]
                valeur_formatee = f"{valeur} {unite}" if valeur else f"0 {unite}"
            else:
                valeur_formatee = f"{valeur}" if valeur else "0"
            return valeur_formatee
        case "non_pertinent":
            return valeur
        case _:
            return str(formate_valeur_xlsx(valeur, champ))


def _export_tableau(champ, data, shape):
    table = shape.table
    _formate_hauteur_tableau(data, table)

    for index_ligne, ligne in enumerate(data, start=1):
        if not ligne:
            continue
        for index_colonne, schema_colonne in enumerate(champ["colonnes"]):
            # la donnée est absente si elle a été enregistrée avant l'ajout de la colonne dans le schéma
            data_cellule = ligne.get(schema_colonne["id"], "")
            cell = table.cell(index_ligne, index_colonne)
            if champ["id"] == "gestion_dechets" and index_colonne == 0:
                # cas particulier du tableau B7-38-ab qui aurait un texte
                # beaucoup trop long dans sa première colonne
                texte = str(data_cellule)
            else:
                texte = formate_valeur(data_cellule, schema_colonne)
            cell.text = texte
            _applique_style_cellule(cell, data_cellule, schema_colonne)


def _formate_hauteur_tableau(data, table, nombre_lignes_titre=1):
    nombre_lignes_a_garder = nombre_lignes_titre + 1  # et première ligne de données
    trs_a_supprimer = [
        table.rows[i]._tr for i in range(nombre_lignes_a_garder, len(table.rows))
    ]
    for tr in trs_a_supprimer:
        table._tbl.remove(tr)

    nombre_lignes_a_ajouter = len(data) - 1  # première ligne déjà présente donc -1
    for _ in range(nombre_lignes_a_ajouter):
        _ajoute_ligne_tableau(table, nombre_lignes_titre)


def _ajoute_ligne_tableau(table, index_ligne_source):
    tr_source = table.rows[index_ligne_source]._tr
    tr_nouveau = copy.deepcopy(tr_source)
    ns = "http://schemas.openxmlformats.org/drawingml/2006/main"
    for t in tr_nouveau.findall(f".//{{{ns}}}t"):
        t.text = ""
    table._tbl.append(tr_nouveau)


def _export_tableau_lignes_fixes(champ, data, shape):
    lignes = champ["lignes"]
    colonnes = champ["colonnes"]
    match lignes:
        case "PAYS":
            table = shape.table
            _formate_hauteur_tableau(data, table)
            for offset_ligne, (code_pays, data_ligne) in enumerate(data.items()):
                cell = table.cell(offset_ligne + 1, 0)
                cell.text = CODES_PAYS_ISO_3166_1[code_pays]
                schema_colonne = colonnes[0]
                data_cellule = data_ligne.get(schema_colonne["id"])
                _applique_style_cellule(cell, data_cellule, schema_colonne)

                for offset_colonne, schema_colonne in enumerate(colonnes):
                    data_cellule = data_ligne.get(schema_colonne["id"])
                    cell = table.cell(offset_ligne + 1, offset_colonne + 1)
                    cell.text = formate_valeur(data_cellule, schema_colonne)
                    _applique_style_cellule(cell, data_cellule, schema_colonne)
        case "RISQUES_CLIMATIQUES":
            table = shape.table
            _formate_hauteur_tableau(data, table)
            for offset_ligne, (id_risque, data_ligne) in enumerate(data.items()):
                cell = table.cell(offset_ligne + 1, 0)
                cell.text = formate_valeur(id_risque, {"type": "auto_id"})
                _applique_style_cellule(cell, id_risque, {"type": "auto_id"})

                for offset_colonne, schema_colonne in enumerate(colonnes):
                    data_cellule = data_ligne.get(schema_colonne["id"])
                    cell = table.cell(offset_ligne + 1, offset_colonne + 1)
                    cell.text = formate_valeur(data_cellule, schema_colonne)
                    _applique_style_cellule(cell, data_cellule, schema_colonne)
        case "THEMATIQUES_DURABILITE" | list():
            if lignes == "THEMATIQUES_DURABILITE":
                lignes_ids = list(THEMATIQUES_DURABILITE.keys())
            else:
                lignes_ids = [ligne["id"] for ligne in lignes]

            if champ["export_pptx"].get("sans_titre_colonne"):
                offset_ligne_car_titre_colonnes = 0
            else:
                offset_ligne_car_titre_colonnes = 1
            for id_ligne, data_ligne in data.items():
                offset_ligne = lignes_ids.index(id_ligne)
                for offset_colonne, schema_colonne in enumerate(colonnes):
                    data_cellule = data_ligne.get(schema_colonne["id"])
                    index_ligne = offset_ligne + offset_ligne_car_titre_colonnes
                    index_colonne = offset_colonne + 1
                    cell = shape.table.cell(index_ligne, index_colonne)
                    cell.text = formate_valeur(data_cellule, schema_colonne)
                    _applique_style_cellule(cell, data_cellule, schema_colonne)


def _applique_style_cellule(cell, data_cellule, champ):
    type_indicateur = champ["type"]
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    for para in cell.text_frame.paragraphs:
        para.font.size = Pt(10)
        para.alignment = PP_ALIGN.CENTER
        if type_indicateur == "choix_binaire_radio":
            ROUGE = RGBColor(192, 0, 0)
            VERT = RGBColor(20, 92, 48)
            if data_cellule:
                para.font.color.rgb = VERT
            else:
                para.font.color.rgb = ROUGE
