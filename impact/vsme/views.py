from functools import wraps
from pathlib import Path

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ObjectDoesNotExist
from django.core.exceptions import PermissionDenied
from django.core.mail import EmailMessage
from django.http.response import Http404
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect
from django.shortcuts import render
from django.urls.base import reverse
from django.utils.html import escape
from django.views.decorators.http import require_POST
from openpyxl import load_workbook
from pptx import Presentation

import utils.htmx as htmx
from entreprises.decorators import entreprise_requise
from habilitations.models import Habilitation
from logs import event_logger
from reglementations.views.vsme import VSMEReglementation
from tableau_de_bord.context import tableau_de_bord_menu_context
from utils.messages import message_error_sans_html
from utils.messages import message_info_sans_html
from utils.messages import message_success_sans_html
from utils.pptx import PPTX_CONTENT_TYPE
from utils.pptx import pptx_bytes
from utils.pptx import pptx_response
from utils.xlsx import XLSX_CONTENT_TYPE
from utils.xlsx import xlsx_bytes
from utils.xlsx import xlsx_response
from vsme.export_pptx import export_rapport_vsme
from vsme.export_xlsx import export_exigence_de_publication
from vsme.forms.partage import PartageForm
from vsme.forms.vsme import create_multiform_from_schema
from vsme.forms.vsme import NON_PERTINENT_FIELD_NAME
from vsme.models import ajoute_donnes_calculees
from vsme.models import annee_est_valide
from vsme.models import Categorie
from vsme.models import ExigenceDePublication
from vsme.models import EXIGENCES_DE_PUBLICATION
from vsme.models import get_exercices_disponibles
from vsme.models import Indicateur
from vsme.models import RapportVSME


ETAPES = {
    "introduction": "Introduction",
    "module_base": "Module de base",
    "module_complet": "Module complet",
}


@login_required
@entreprise_requise
def etape_vsme(request, entreprise, etape):
    match etape:
        case "introduction":
            template_name = "etapes/introduction.html"
        case "module_base":
            template_name = "etapes/module-base.html"
        case "module_complet":
            template_name = "etapes/module-complet.html"
        case _:
            raise Http404("Etape VSME inconnue")

    context = {
        "entreprise": entreprise,
        "reglementation": VSMEReglementation,
        "etape_courante": etape,
        "titre": ETAPES[etape],
        "etapes": ETAPES,
    }

    event_logger.info(
        "view:vsme",
        {
            "etape": etape,
            "idEntreprise": entreprise.id,
            "idUtilisateur": request.user.pk,
        },
    )

    return render(request, template_name, context=context)


@login_required
@entreprise_requise
def categories_vsme(request, entreprise, annee=None):
    if htmx.is_htmx(request):
        annee = request.GET["annee"]
        redirect_to = reverse(
            "vsme:categories_vsme",
            args=[entreprise.id_public, annee],
        )
        return htmx.HttpResponseHXRedirect(redirect_to)

    annee_par_defaut = entreprise.dernier_exercice_clos.date_cloture.year
    annee = annee or annee_par_defaut

    # Vérifier que l'année est valide pour cette entreprise
    if not annee_est_valide(annee, entreprise):
        message_error_sans_html(
            request,
            f"L'année {annee} n'est pas valide pour un rapport VSME.",
        )
        return redirect("vsme:categories_vsme", id_public=entreprise.id_public)

    rapport_vsme, created = RapportVSME.objects.get_or_create(
        entreprise=entreprise, annee=annee
    )

    if request.method == "POST":
        if not rapport_vsme.est_complet:
            raise PermissionDenied()
        partage_form = PartageForm(data=request.POST)
        if partage_form.is_valid():
            email = partage_form.cleaned_data["email"]
            _envoie_partage_vsme_email(rapport_vsme, email)
            message_success_sans_html(
                request, f"Le rapport VSME a été envoyé à {escape(email)}."
            )
            return redirect(request.path)
        else:
            message_error_sans_html(
                request,
                "Le rapport VSME n'a pas été envoyé car l'adresse e-mail n'est pas valide.",
            )
    else:
        partage_form = PartageForm()

    # Message informatif lors du changement d'année
    # On affiche le message si l'année n'est pas l'année par défaut
    # ou si l'utilisateur vient de créer un nouveau rapport
    if annee != annee_par_defaut or created:
        message_info_sans_html(
            request,
            f"Vous travaillez sur le rapport VSME de l'exercice {entreprise.exercice_par_annee_cloture(annee).annees_formattees}.",
        )

    context = tableau_de_bord_menu_context(entreprise)
    context |= {
        "rapport_vsme": rapport_vsme,
        "exercices_disponibles": get_exercices_disponibles(entreprise),
        "form": partage_form,
    }
    return render(request, "vsme/categories.html", context=context)


def _envoie_partage_vsme_email(rapport_vsme, destinataire):
    email = EmailMessage(
        to=[destinataire],
        from_email=settings.DEFAULT_FROM_EMAIL,
    )
    email.template_id = settings.BREVO_PARTAGE_VSME_TEMPLATE
    email.merge_global_data = {
        "nom_entreprise": rapport_vsme.entreprise.denomination,
        "exercice": rapport_vsme.exercice.annees_formattees,
    }
    email.attach("vsme.xlsx", xlsx_bytes(_genere_xlsx(rapport_vsme)), XLSX_CONTENT_TYPE)
    email.attach("vsme.pptx", pptx_bytes(_genere_pptx(rapport_vsme)), PPTX_CONTENT_TYPE)
    email.send()


def rapport_vsme_requis(function):
    @wraps(function)
    def wrap(request, vsme_id, *args, **kwargs):
        rapport_vsme = get_object_or_404(RapportVSME, id=vsme_id)

        if not Habilitation.existe(rapport_vsme.entreprise, request.user):
            raise PermissionDenied()

        return function(request, rapport_vsme, *args, **kwargs)

    return wrap


@login_required
@rapport_vsme_requis
def categorie_vsme(request, rapport_vsme, categorie_id):
    categorie = Categorie.par_id(categorie_id)
    if not categorie:
        raise Http404("Catégorie VSME inconnue")
    exigences_de_publication_applicables = (
        rapport_vsme.exigences_de_publication_applicables()
    )
    exigences_de_publication = categorie.exigences_de_publication()
    for exigence in exigences_de_publication:
        exigence.est_applicable = exigence in exigences_de_publication_applicables
    context = tableau_de_bord_menu_context(rapport_vsme.entreprise)
    context |= {
        "rapport_vsme": rapport_vsme,
        "categorie": categorie,
        "exigences_de_publication": exigences_de_publication,
    }
    return render(request, "vsme/categorie.html", context=context)


@login_required
@rapport_vsme_requis
def exigence_de_publication_vsme(request, rapport_vsme, exigence_de_publication_code):
    exigence_de_publication = EXIGENCES_DE_PUBLICATION.get(exigence_de_publication_code)
    if not exigence_de_publication:
        raise Http404("Exigence de publication VSME inconnue")
    indicateurs_completes = rapport_vsme.indicateurs_completes_par_exigence(
        exigence_de_publication
    )
    indicateurs_applicables = rapport_vsme.indicateurs_applicables_par_exigence(
        exigence_de_publication
    )
    exigence_de_publication_schema = exigence_de_publication.load_json_schema()
    indicateurs = [
        dict(
            indicateur,
            id=id,
            est_complete=id in indicateurs_completes,
            est_applicable=id in indicateurs_applicables,
        )
        for id, indicateur in exigence_de_publication_schema.items()
    ]

    context = tableau_de_bord_menu_context(rapport_vsme.entreprise)
    context |= {
        "rapport_vsme": rapport_vsme,
        "exigence_de_publication": exigence_de_publication,
        "indicateurs": indicateurs,
    }
    return render(request, "vsme/exigence_de_publication.html", context=context)


class IndicateurInconnu(Exception):
    pass


@login_required
@rapport_vsme_requis
def indicateur_vsme(request, rapport_vsme, indicateur_schema_id):
    try:
        indicateur_schema = load_indicateur_schema(indicateur_schema_id)
    except IndicateurInconnu:
        raise Http404("Indicateur VSME inconnu")

    exigence_de_publication = ExigenceDePublication.par_indicateur_schema_id(
        indicateur_schema_id
    )
    exigence_de_publication_url = reverse(
        "vsme:exigence_de_publication_vsme",
        args=[rapport_vsme.id, exigence_de_publication.code],
    )

    if not htmx.is_htmx(request):
        return redirect(exigence_de_publication_url)

    indicateur_est_applicable, explication_non_applicable = (
        rapport_vsme.indicateur_est_applicable(indicateur_schema_id)
    )

    try:
        indicateur = rapport_vsme.indicateurs.get(schema_id=indicateur_schema_id)
    except ObjectDoesNotExist:
        indicateur = None

    analyses_ia = []

    if request.method == "POST":
        if not indicateur_est_applicable:
            raise PermissionDenied()
        if delete_field_name := request.POST.get("supprimer-ligne"):
            data = request.POST.copy()
            data[delete_field_name] = True
        else:
            data = request.POST

        multiform = create_multiform_from_schema(indicateur_schema, rapport_vsme)(
            data,
            initial=indicateur.data if indicateur else None,
        )

        if "enregistrer" in request.POST:
            if multiform.is_valid():
                if indicateur:
                    indicateur.data = multiform.cleaned_data
                else:
                    indicateur = Indicateur(
                        rapport_vsme=rapport_vsme,
                        schema_id=indicateur_schema_id,
                        data=multiform.cleaned_data,
                    )
                indicateur.save()
                message_success_sans_html(
                    request,
                    f"L'indicateur « {indicateur_schema["titre"]} » a bien été enregistré.",
                )
                return htmx.HttpResponseHXRedirect(exigence_de_publication_url)
        elif "ajouter-ligne" in request.POST:
            if multiform.is_valid():
                data = ajoute_donnes_calculees(
                    indicateur_schema_id, rapport_vsme, multiform.cleaned_data
                )
                multiform = create_multiform_from_schema(
                    indicateur_schema,
                    rapport_vsme,
                    id_tableau_ligne_ajoutee=request.POST["ajouter-ligne"],
                )(initial=data)
        elif "supprimer-ligne" in request.POST:
            if multiform.is_valid():
                data = ajoute_donnes_calculees(
                    indicateur_schema_id, rapport_vsme, multiform.cleaned_data
                )
                multiform = create_multiform_from_schema(
                    indicateur_schema,
                    rapport_vsme,
                )(initial=data)
        else:
            # un champ a déclenché un raffraichissement dynamique du formulaire (non pertinent, calcul...)
            if multiform.is_valid():
                data = ajoute_donnes_calculees(
                    indicateur_schema_id, rapport_vsme, multiform.cleaned_data
                )

            # Réinstancie le formulaire avec un initial mais sans data liée pour éviter de la validation et affichage d'erreurs
            multiform = create_multiform_from_schema(
                indicateur_schema,
                rapport_vsme,
            )(initial=data)

    else:  # GET
        infos_preremplissage = None
        infos_analyses_ia = rapport_vsme.entreprise.analyses_ia.filter(
            resultat_json_v2__has_key=indicateur_schema_id
        ).values("nom", "resultat_json_v2")
        analyses_ia = [
            {
                "nom": info_analyses_ia["nom"],
                "resultats": info_analyses_ia["resultat_json_v2"][indicateur_schema_id],
            }
            for info_analyses_ia in infos_analyses_ia
        ]
        for analyse_ia in analyses_ia:
            for resultat in analyse_ia["resultats"]:
                for champ in indicateur_schema["champs"]:
                    if champ["id"] == resultat["champ_id"]:
                        if champ["type"] in ("tableau", "tableau_lignes_fixes"):
                            resultat["champ_label"] = indicateur_schema["titre"]
                        else:
                            resultat["champ_label"] = champ["label"]

                        if champ["type"] not in ("nombre_decimal", "nombre_entier"):
                            resultat["unite"] = ""
                        if resultat["colonne_id"]:
                            for colonne in champ["colonnes"]:
                                if colonne["id"] == resultat["colonne_id"]:
                                    colonne_label = colonne["label"]
                            resultat["colonne_label"] = colonne_label

        data = indicateur.data if indicateur else {}
        if not data:
            infos_preremplissage = preremplit_indicateur(
                indicateur_schema_id, rapport_vsme
            )
        multiform = create_multiform_from_schema(
            indicateur_schema,
            rapport_vsme,
            infos_preremplissage=infos_preremplissage,
        )(
            initial=data,
        )

        if not indicateur_est_applicable:
            multiform.disable_all_fields()

    context = {
        "analyses_ia": analyses_ia,
        "entreprise": rapport_vsme.entreprise,
        "multiform": multiform,
        "indicateur_schema": indicateur_schema,
        "indicateur_schema_id": indicateur_schema_id,
        "indicateur_est_applicable": indicateur_est_applicable,
        "explication_non_applicable": explication_non_applicable,
        "rapport_vsme": rapport_vsme,
        "exigence_de_publication": exigence_de_publication,
    }
    return render(request, "fragments/indicateur.html", context=context)


@login_required
@rapport_vsme_requis
@require_POST
def reinitialiser_indicateur_vsme(request, rapport_vsme, indicateur_schema_id):
    try:
        indicateur_schema = load_indicateur_schema(indicateur_schema_id)
    except IndicateurInconnu:
        raise Http404("Indicateur VSME inconnu")

    rapport_vsme.indicateurs.filter(schema_id=indicateur_schema_id).delete()

    exigence_de_publication = ExigenceDePublication.par_indicateur_schema_id(
        indicateur_schema_id
    )
    message_success_sans_html(
        request,
        f"L'indicateur « {indicateur_schema['titre']} » a bien été réinitialisé.",
    )
    return redirect(
        "vsme:exigence_de_publication_vsme",
        vsme_id=rapport_vsme.id,
        exigence_de_publication_code=exigence_de_publication.code,
    )


def load_indicateur_schema(indicateur_schema_id):
    exigence_de_publication_code = indicateur_schema_id.split("-")[0]
    try:
        exigence_de_publication_schema = EXIGENCES_DE_PUBLICATION[
            exigence_de_publication_code
        ].load_json_schema()
        return dict(
            exigence_de_publication_schema[indicateur_schema_id],
            schema_id=indicateur_schema_id,
        )
    except KeyError:
        raise IndicateurInconnu()


def preremplit_indicateur(indicateur_schema_id, rapport_vsme):
    if preremplissage_lee := rapport_vsme.preremplissages_lee.filter(
        schema_id=indicateur_schema_id
    ).first():
        return {
            "initial": preremplissage_lee.data,
            "source": {
                "nom": "votre espace Les entreprises s'engagent",
                "url": "https://lesentreprises-sengagent.gouv.fr",
            },
        }
    infos_preremplissage = {}
    match indicateur_schema_id:
        case "B1-24-e-i":  # indicateur forme juridique
            entreprise = rapport_vsme.entreprise
            if entreprise.sans_siren:
                infos_preremplissage["initial"] = {
                    # Personne morale de droit étranger, non immatriculée au RCS
                    "forme_juridique": "32",
                    "coopérative": False,
                }
                infos_preremplissage["source"] = {
                    "nom": "l'entreprise (pays)",
                    "url": reverse("entreprises:entreprises"),
                }
            elif entreprise.categorie_juridique_sirene:
                forme_juridique = str(entreprise.categorie_juridique_sirene)[:2]
                infos_preremplissage["initial"] = {
                    "forme_juridique": forme_juridique,
                    "coopérative": forme_juridique in ("51", "63"),
                }
                infos_preremplissage["source"] = {
                    "nom": "l'Annuaire des Entreprise",
                    "url": "https://annuaire-entreprises.data.gouv.fr/",
                }
        case "B8-40" | "B10-42-b":
            # indicateur taux de rotation du personnel | écart rémunération hommes/femmes
            nombre_salaries = rapport_vsme.nombre_salaries
            if nombre_salaries is None:
                pass
            elif nombre_salaries < 50 or (
                nombre_salaries < 150 and indicateur_schema_id == "B10-42-b"
            ):
                infos_preremplissage["initial"] = {
                    NON_PERTINENT_FIELD_NAME: True,
                }
                infos_preremplissage["source"] = {
                    "nom": "l'indicateur Nombre de salariés dans B1",
                    "url": reverse(
                        "vsme:exigence_de_publication_vsme",
                        args=[rapport_vsme.id, "B1"],
                    ),
                }

    if not infos_preremplissage:
        autres_rapports = (
            RapportVSME.objects.filter(entreprise=rapport_vsme.entreprise)
            .exclude(id=rapport_vsme.id)
            .exclude(annee__gt=rapport_vsme.annee)
            .order_by("-annee")
        )
        for autre_rapport in autres_rapports:
            if indicateur := Indicateur.objects.filter(
                rapport_vsme=autre_rapport, schema_id=indicateur_schema_id
            ).first():
                code_exigence = indicateur_schema_id.split("-")[0]
                infos_preremplissage["initial"] = indicateur.data
                infos_preremplissage["source"] = {
                    "nom": f"votre rapport VSME {autre_rapport.annee}",
                    "url": reverse(
                        "vsme:exigence_de_publication_vsme",
                        args=[autre_rapport.id, code_exigence],
                    ),
                }
                break

    return infos_preremplissage


@login_required
@rapport_vsme_requis
def export_vsme_xlsx(request, rapport_vsme):
    event_logger.info(
        "view:export_vsme_xlsx",
        {"rapportVsme": rapport_vsme.id, "idUtilisateur": request.user.pk},
    )

    return xlsx_response(_genere_xlsx(rapport_vsme), "vsme.xlsx")


def _genere_xlsx(rapport_vsme):
    indicateurs_par_schema_id = {}
    for indicateur in rapport_vsme.indicateurs.all():
        if rapport_vsme.indicateur_est_applicable(indicateur.schema_id)[0]:
            indicateurs_par_schema_id[indicateur.schema_id] = indicateur

    chemin_xlsx = Path(settings.BASE_DIR, "vsme/exports/vsme.xlsx")
    workbook = load_workbook(chemin_xlsx)

    # Toutes les exigences de publications sont ajoutées au template d'export_vsme_xlsx
    codes_exigences_de_publication_exportables = EXIGENCES_DE_PUBLICATION.keys()

    exigences_de_publication_applicables = (
        rapport_vsme.exigences_de_publication_applicables()
    )
    for exigence_de_publication in exigences_de_publication_applicables:
        export_exigence_de_publication(
            exigence_de_publication, workbook, indicateurs_par_schema_id
        )

    # supprime les onglets des exigences de publication non applicables
    codes_exigences_de_publication_applicables = [
        e.code for e in exigences_de_publication_applicables
    ]
    codes_exigences_de_publication_a_supprimer = [
        code
        for code in codes_exigences_de_publication_exportables
        if code not in codes_exigences_de_publication_applicables
    ]
    for code in codes_exigences_de_publication_a_supprimer:
        nom_onglet = code
        workbook.remove(workbook[nom_onglet])

    # adapte le texte présent dans une cellule du premier onglet
    choix_module = rapport_vsme.choix_module or rapport_vsme.CHOIX_MODULE_PAR_DEFAUT
    match choix_module:
        case rapport_vsme.CHOIX_MODULE_COMPLET:
            texte = "Module complet"
        case rapport_vsme.CHOIX_MODULE_BASE:
            texte = "Module de base"
    workbook[">>> "]["C13"] = texte

    return workbook


@login_required
@rapport_vsme_requis
def export_vsme_pptx(request, rapport_vsme):
    event_logger.info(
        "view:export_vsme_pptx",
        {"rapportVsme": rapport_vsme.id, "idUtilisateur": request.user.pk},
    )

    return pptx_response(_genere_pptx(rapport_vsme), "vsme.pptx")


def _genere_pptx(rapport_vsme):
    chemin_pptx = Path(settings.BASE_DIR, "vsme/exports/vsme.pptx")
    presentation = Presentation(chemin_pptx)
    export_rapport_vsme(rapport_vsme, presentation)
    return presentation
