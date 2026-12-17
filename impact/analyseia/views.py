import json
from pathlib import Path

import sentry_sdk
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.mail import EmailMessage
from django.http import Http404
from django.http import HttpResponse
from django.http.response import HttpResponseBadRequest
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from openpyxl import load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.utils.exceptions import IllegalCharacterError

from api import analyse_ia
from api.exceptions import APIError
from entreprises.decorators import entreprise_requise
from entreprises.models import CODE_PAYS_FRANCE
from entreprises.models import Entreprise
from habilitations.models import Habilitation
from reglementations.enums import ESRS
from reglementations.views.csrd.csrd import contexte_d_etape
from tableau_de_bord.context import tableau_de_bord_menu_context
from utils.messages import message_error_sans_html
from utils.messages import message_success_sans_html
from utils.xlsx import xlsx_response
from vsme.models import ExigenceDePublication
from vsme.models import Indicateur

from .decorators import analyse_requise
from .decorators import csrd_valide_si_presente
from .forms import AnalyseIAForm
from .helpers import normalise_titre_esrs
from .helpers import normalise_titre_pour_nom_de_fichier
from .helpers import synthese_analyse_v1
from .helpers import synthese_analyse_v2
from .models import AnalyseIA


def _contexte_analyses(entreprise, form=None):
    context = tableau_de_bord_menu_context(entreprise)
    context |= {
        "form": form or AnalyseIAForm(),
        "analyses_ia": entreprise.analyses_ia.all(),
        "synthese_v1": synthese_analyse_v1(entreprise.analyses_ia.v1_reussies()),
        "synthese_v2": synthese_analyse_v2(entreprise.analyses_ia.v2_reussies()),
    }
    return context


@login_required
@entreprise_requise
def analyses(request, entreprise):
    return render(request, "analyseia/accueil.html", _contexte_analyses(entreprise))


@login_required
def redirection_analyses_par_siren(request, siren):
    # les e-mails de résultats d'analyse IA envoyés avant le passage à l'id_public contiennent le SIREN
    entreprise = get_object_or_404(
        Entreprise, code_pays=CODE_PAYS_FRANCE, identifiant=siren
    )
    if not Habilitation.existe(entreprise, request.user):
        raise PermissionDenied
    return redirect("analyseia:analyses", id_public=entreprise.id_public)


@login_required
@entreprise_requise
@csrd_valide_si_presente
@require_http_methods(["POST"])
def ajout_document(request, entreprise, csrd=None):
    relation = "csrd" if csrd else "entreprises"
    data = {**request.POST}
    form = AnalyseIAForm(data=data, files=request.FILES)
    if form.is_valid():
        form.save()
        # les analyses IA étant désormais génériques,
        # on effectue le rattachement soit à l'entreprise
        # soit au rapport CSRD
        if csrd:
            form.instance.rapports_csrd.add(csrd)
        else:
            entreprise.analyses_ia.add(form.instance)
        message_success_sans_html(request, "Document ajouté")
        if relation == "entreprises":
            redirection = redirect("analyseia:analyses", id_public=entreprise.id_public)
        else:
            redirection = redirect(
                "reglementations:gestion_csrd",
                id_public=entreprise.id_public,
                id_etape="analyse-ecart",
            )
        return redirection
    else:
        if relation == "entreprises":
            return render(
                request,
                "analyseia/accueil.html",
                _contexte_analyses(entreprise, form),
                status=400,
            )
        else:
            id_etape = "analyse-ecart"
            context = contexte_d_etape(id_etape, csrd, form)
            template_name = f"reglementations/csrd/etape-{id_etape}.html"
            return render(request, template_name, context, status=400)


@login_required
@analyse_requise
@require_http_methods(["POST"])
def suppression(request, analyse):
    relation = "entreprises" if analyse.entreprises.count() else "csrd"
    entreprise = analyse.entreprise
    analyse.delete()
    analyse.fichier.delete(save=False)
    message_success_sans_html(request, "Document supprimé")
    if relation == "entreprises":
        redirection = redirect("analyseia:analyses", id_public=entreprise.id_public)
    else:
        redirection = redirect(
            "reglementations:gestion_csrd",
            id_public=entreprise.id_public,
            id_etape="analyse-ecart",
        )
    return redirection


@login_required
@analyse_requise
@require_http_methods(["POST"])
def lancement_analyse(request, analyse, version_ia):
    if (version_ia == 1 and analyse.etat_v1 != "success") or (
        version_ia == 2 and analyse.etat_v2 != "success"
    ):
        try:
            callback_url = request.build_absolute_uri(
                reverse(
                    "analyseia:actualisation_etat",
                    kwargs={
                        "id_analyse": analyse.id,
                        "version_ia": version_ia,
                    },
                )
            )
            etat = analyse_ia.lancement_analyse(
                analyse.id, analyse.fichier.url, version_ia, callback_url
            )
            if version_ia == 1:
                analyse.etat_v1 = etat
            else:
                analyse.etat_v2 = etat
            analyse.save()
            message_success_sans_html(
                request,
                "L'analyse a bien été lancée. Celle-ci peut prendre entre quelques secondes et quelques heures. Vous recevrez un email lorsque les résultats seront disponibles.",
            )
        except APIError as exception:
            message_error_sans_html(request, exception)

    relation = "entreprises" if analyse.entreprises.count() else "csrd"
    if relation == "entreprises":
        redirection = redirect(
            "analyseia:analyses", id_public=analyse.entreprise.id_public
        )
    else:
        redirection = redirect(
            "reglementations:gestion_csrd",
            id_public=analyse.entreprise.id_public,
            id_etape="analyse-ecart",
        )
    return redirection


@csrf_exempt
@require_http_methods(["POST"])
def actualisation_etat(request, id_analyse, version_ia):
    # callback pour l'API IA qui renvoie le statut de l'analyse IA à la fin de chaque étape de l'analyse
    analyse = get_object_or_404(AnalyseIA, pk=id_analyse)
    try:
        status = request.POST["status"]
        message = request.POST.get("msg")
        resultat_json = request.POST.get("resultat_json")
        if version_ia == 1:
            analyse.etat_v1 = status
            if message:
                analyse.message_v1 = message
            if status == "success":
                analyse.resultat_json_v1 = resultat_json
        else:
            analyse.etat_v2 = status
            if message:
                analyse.message_v2 = message
            if status == "success":
                analyse.resultat_json_v2 = _extraction_resultat_v2(resultat_json)
    except KeyError:
        return HttpResponseBadRequest()
    analyse.save()
    if status in ("success", "error"):
        relation = "entreprises" if analyse.entreprises.count() else "csrd"
        if relation == "entreprises":
            path = reverse(
                "analyseia:analyses", kwargs={"id_public": analyse.entreprise.id_public}
            )
        else:
            path = reverse(
                "reglementations:gestion_csrd",
                kwargs={
                    "id_public": analyse.entreprise.id_public,
                    "id_etape": "analyse-ecart",
                },
            )
        try:
            _envoie_resultat_ia_email(
                analyse.entreprise,
                f"{request.build_absolute_uri(path)}#onglets",
                version_ia,
            )
        except Exception as e:
            with sentry_sdk.new_scope() as scope:
                scope.set_level("info")
                sentry_sdk.capture_exception(e)

    return HttpResponse("OK")


def _extraction_resultat_v2(resultat_json):
    resultats = json.loads(resultat_json)
    donnees_a_enregistrer = {}
    for resultat in resultats:

        code_indicateur = resultat["matched_rse_code"]
        if code_indicateur != "nan" and resultat["Valeur"] != "NA":
            if code_indicateur not in donnees_a_enregistrer:
                donnees_a_enregistrer[code_indicateur] = []
            colonne_id = (
                resultat["matched_rse_colonne_id"]
                if resultat["matched_rse_colonne_id"] != "nan"
                else None
            )
            unite = (
                resultat["Unité extraite"]
                if resultat["Unité extraite"] != "NA"
                else None
            )
            donnees_a_enregistrer[code_indicateur].append(
                {
                    "unite": unite,
                    "valeur": resultat["Valeur"],
                    "paragraphe": resultat["Paragraphe source"],
                    "champ_id": resultat["matched_rse_champs_id"],
                    "colonne_id": colonne_id,
                }
            )
    return donnees_a_enregistrer


@login_required
@analyse_requise
def resultat_v1(request, analyse, rendu):
    chemin_xlsx = Path(
        settings.BASE_DIR, f"analyseia/xlsx/v1/{rendu}/template_synthese_ESG.xlsx"
    )
    workbook = load_workbook(chemin_xlsx)
    worksheet = workbook[">>>"]
    worksheet["C14"] = ""
    if rendu == "theme":
        worksheet = workbook["Phrases relatives aux ESG"]
    else:
        worksheet = workbook["Phrases relatives aux ESRS"]

    prefixe_ESRS = rendu == "esrs"
    _ajoute_lignes_resultat_ia_v1(worksheet, analyse, True, None, prefixe_ESRS)
    return xlsx_response(workbook, "resultats.xlsx")


# TODO: externaliser ?


def _ajoute_lignes_resultat_ia_v1(
    worksheet, document, avec_nom_fichier, contrainte_esrs, prefixe_ESRS=False
):
    if not document.resultat_json_v1:
        return
    data = json.loads(document.resultat_json_v1)
    for esrs, contenus in data.items():
        for contenu in contenus:
            if esrs != "Non ESRS" and (
                (not contrainte_esrs) or contrainte_esrs in esrs
            ):
                if avec_nom_fichier:
                    ligne = [
                        normalise_titre_esrs(esrs, prefixe_ESRS=prefixe_ESRS),
                        document.nom,
                        contenu["PAGES"],
                        contenu["TEXTS"],
                    ]
                else:
                    ligne = [
                        normalise_titre_esrs(esrs, prefixe_ESRS=prefixe_ESRS),
                        contenu["PAGES"],
                        contenu["TEXTS"],
                    ]
                try:
                    worksheet.append(ligne)
                except IllegalCharacterError:
                    ligne[-1] = ILLEGAL_CHARACTERS_RE.sub("", contenu["TEXTS"])
                    worksheet.append(ligne)


def _envoie_resultat_ia_email(entreprise, resultat_ia_url, version_ia):
    destinataires = [utilisateur.email for utilisateur in entreprise.users.all()]

    email = EmailMessage(
        to=destinataires,
        from_email=settings.DEFAULT_FROM_EMAIL,
    )
    email.template_id = settings.BREVO_RESULTAT_ANALYSE_IA_TEMPLATE

    email.merge_global_data = {
        "resultat_ia_url": resultat_ia_url,
        "version_ia": version_ia,
    }
    email.send()


@login_required
@entreprise_requise
@csrd_valide_si_presente
def synthese_resultat_v1(request, entreprise, csrd=None):
    rendu = "esrs" if csrd else "theme"
    chemin_xlsx = Path(
        settings.BASE_DIR, f"analyseia/xlsx/v1/{rendu}/template_synthese_ESG.xlsx"
    )
    workbook = load_workbook(chemin_xlsx)
    if rendu == "theme":
        worksheet = workbook["Phrases relatives aux ESG"]
        documents = entreprise.analyses_ia.v1_reussies()
    else:
        worksheet = workbook["Phrases relatives aux ESRS"]
        documents = csrd.analyses_ia.v1_reussies()

    prefixe_ESRS = rendu == "esrs"
    for document in documents:
        _ajoute_lignes_resultat_ia_v1(worksheet, document, True, None, prefixe_ESRS)
    return xlsx_response(workbook, "synthese_resultats.xlsx")


@login_required
@entreprise_requise
@csrd_valide_si_presente
def synthese_resultat_v1_par_ESRS(request, entreprise, code_esrs, csrd=None):
    if code_esrs not in ESRS.codes():
        raise Http404

    rendu = "esrs" if csrd else "theme"
    prefixe_ESRS = rendu == "esrs"
    chemin_xlsx = Path(
        settings.BASE_DIR,
        f"analyseia/xlsx/v1/{rendu}/template_synthese_{code_esrs[0]}.xlsx",
    )
    workbook = load_workbook(chemin_xlsx)
    worksheet = workbook[">>>"]
    titre = normalise_titre_esrs(f"ESRS {code_esrs}", prefixe_ESRS=prefixe_ESRS)
    worksheet["C14"] = titre
    if rendu == "theme":
        worksheet = workbook["Phrases relatives aux ESG"]
        documents = entreprise.analyses_ia.v1_reussies()
    else:
        worksheet = workbook["Phrases relatives aux ESRS"]
        documents = csrd.analyses_ia.v1_reussies()

    for document in documents:
        _ajoute_lignes_resultat_ia_v1(
            worksheet, document, True, code_esrs, prefixe_ESRS
        )
    if rendu == "theme":
        titre_pour_nom_de_fichier = normalise_titre_pour_nom_de_fichier(titre)
        nom_de_fichier = f"resultats_{titre_pour_nom_de_fichier}.xlsx"
    else:
        nom_de_fichier = f"resultats_ESRS_{code_esrs}.xlsx"
    return xlsx_response(workbook, nom_de_fichier)


@login_required
@analyse_requise
def resultat_v2(request, analyse):
    chemin_xlsx = Path(settings.BASE_DIR, "analyseia/xlsx/v2/template_infos_VSME.xlsx")
    workbook = load_workbook(chemin_xlsx)
    worksheet = workbook["Informations VSME"]
    _ajoute_lignes_resultat_ia_v2(worksheet, analyse)
    return xlsx_response(workbook, "resultats_vsme.xlsx")


def _ajoute_lignes_resultat_ia_v2(worksheet, document):
    if not document.resultat_json_v2:
        return

    for code_indicateur, contenus in document.resultat_json_v2.items():
        try:
            schema_indicateur = Indicateur.get_schema(code_indicateur)
        except KeyError:  # l'indicateur n'existe pas ou plus
            continue
        exigence = ExigenceDePublication.par_indicateur_schema_id(code_indicateur)
        schema_champs = schema_indicateur["champs"]
        for contenu in contenus:
            for schema_champ in schema_champs:
                if schema_champ["id"] == contenu["champ_id"]:
                    label_champ = schema_champ["label"]
                    label_colonne = ""
                    if contenu["colonne_id"] and "colonnes" in schema_champ:
                        for schema_colonne in schema_champ["colonnes"]:
                            if contenu["colonne_id"] == schema_colonne["id"]:
                                label_colonne = schema_colonne["label"]
                                break
                    break
            ligne = [
                f"{exigence.code} - {exigence.nom}",
                schema_indicateur["titre"],
                document.nom,
                label_champ,
                label_colonne,
                contenu["valeur"],
                contenu["unite"],
                contenu["paragraphe"],
            ]
            try:
                worksheet.append(ligne)
            except IllegalCharacterError:
                ligne = [
                    ILLEGAL_CHARACTERS_RE.sub("", valeur)
                    if isinstance(valeur, str)
                    else valeur
                    for valeur in ligne
                ]
                worksheet.append(ligne)


@login_required
@entreprise_requise
def synthese_resultat_v2(request, entreprise):
    chemin_xlsx = Path(settings.BASE_DIR, "analyseia/xlsx/v2/template_infos_VSME.xlsx")
    workbook = load_workbook(chemin_xlsx)
    worksheet = workbook["Informations VSME"]
    for analyse in entreprise.analyses_ia.v2_reussies():
        _ajoute_lignes_resultat_ia_v2(worksheet, analyse)
    return xlsx_response(workbook, "resultats_vsme.xlsx")


# Fragments / HTMX


@login_required
@analyse_requise
def statut_analyse_ia(request, analyse):
    return render(
        request,
        "fragments/statut_analyse.html",
        {
            "analyse": analyse,
        },
    )
