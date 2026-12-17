from datetime import date

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import BadRequest
from django.core.exceptions import ObjectDoesNotExist
from django.shortcuts import redirect
from django.shortcuts import render

import api.infos_entreprise
from api.exceptions import APIError
from entreprises.forms import EntrepriseAttachForm
from entreprises.forms import EntrepriseDetachForm
from entreprises.forms import EntrepriseQualificationForm
from entreprises.forms import PreremplissageSirenForm
from habilitations.models import Habilitation
from habilitations.models import HabilitationError
from users.forms import message_erreur_administrateurs
from utils.messages import message_error_sans_html
from utils.messages import message_success_sans_html

from .decorators import entreprise_avec_siren_requis
from .models import CODE_PAYS_FRANCE
from .models import Entreprise


def get_current_entreprise(request):
    if id_entreprise := request.session.get("entreprise"):
        try:
            entreprise = Entreprise.objects.get(id=id_entreprise)
        except ObjectDoesNotExist:
            entreprise = None
            del request.session["entreprise"]
    elif request.user.is_authenticated and (
        entreprises := request.user.entreprise_set.all()
    ):
        entreprise = entreprises[0]
    else:
        entreprise = None
    return entreprise


@login_required()
def index(request):
    if request.POST:
        if request.POST["action"] == "attach":
            return attach(request)
        else:
            form = EntrepriseDetachForm(request.POST)
            if form.is_valid():
                try:
                    entreprise = Entreprise.objects.get(
                        id_public=form.cleaned_data["id_public"]
                    )
                    Habilitation.retirer(entreprise, request.user)
                    id_entreprise_en_session = request.session.get("entreprise")
                    if id_entreprise_en_session == entreprise.id:
                        del request.session["entreprise"]
                    message_success_sans_html(
                        request,
                        f"Votre compte n'est plus rattaché à l'entreprise {entreprise.denomination}",
                    )
                    return redirect("entreprises:entreprises")
                except ObjectDoesNotExist:
                    message_error_sans_html(request, "Impossible de quitter cette entreprise")
                except HabilitationError as h_err:
                    message_error_sans_html(request, str(h_err))
            en_provenance_du_tableau_de_bord = request.META.get(
                "HTTP_REFERER"
            ) and "tableau-de-bord" in request.META.get("HTTP_REFERER")
            return (
                redirect("tableau_de_bord:resume")
                if en_provenance_du_tableau_de_bord
                else redirect("entreprises:entreprises")
            )

    return render(
        request,
        "entreprises/index.html",
        {"form": EntrepriseAttachForm(est_francais=request.user.est_francais)},
    )


class _InvalidRequest(Exception):
    pass


def attach(request):
    form = EntrepriseAttachForm(request.POST, est_francais=request.user.est_francais)
    try:
        if form.is_valid():
            code_pays = form.cleaned_data["code_pays"]
            identifiant = form.cleaned_data["identifiant"]
            if entreprises := Entreprise.objects.filter(
                code_pays=code_pays, identifiant=identifiant
            ):
                entreprise = entreprises[0]
            elif code_pays == CODE_PAYS_FRANCE:
                entreprise = Entreprise.search_and_create_entreprise(identifiant)
            else:
                entreprise = Entreprise.objects.create(
                    code_pays=code_pays,
                    identifiant=identifiant,
                    denomination=form.cleaned_data["denomination"],
                )
            if habilitations := Habilitation.objects.filter(
                entreprise=entreprise
            ).all():
                for habilitation in habilitations:
                    if habilitation.user == request.user:
                        raise _InvalidRequest(
                            "Impossible d'ajouter cette entreprise. Vous y êtes déjà rattaché·e."
                        )
                cause_erreur = message_erreur_administrateurs(
                    [habilitation.user for habilitation in habilitations]
                )
            if habilitations := Habilitation.objects.filter(
                entreprise=entreprise
            ).all():
                cause_erreur = message_erreur_administrateurs(
                    [habilitation.user for habilitation in habilitations]
                )
                raise _InvalidRequest(
                    f"Impossible d'ajouter cette entreprise. {cause_erreur}"
                )

            else:
                Habilitation.ajouter(
                    entreprise,
                    request.user,
                    fonctions=form.cleaned_data["fonctions"],
                )
        else:
            raise _InvalidRequest(
                "Impossible d'ajouter cette entreprise car les données sont incorrectes."
            )
    except (_InvalidRequest, APIError, HabilitationError) as exception:
        message_error_sans_html(
            request,
            exception,
        )
        return render(request, "entreprises/index.html", {"form": form})

    message_success_sans_html(request, "L'entreprise a été ajoutée.")
    return redirect("entreprises:entreprises")


@login_required
@entreprise_avec_siren_requis
def qualification(request, entreprise):
    # Le décorateur @entreprise_avec_siren_requis fournit déjà l'entreprise et vérifie l'habilitation

    if request.POST:
        form = EntrepriseQualificationForm(data=request.POST, entreprise=entreprise)
        if form.is_valid():
            form.save()

            message_success_sans_html(
                request, "Les informations de l'entreprise ont été mises à jour."
            )
            return redirect(
                "tableau_de_bord:resume", id_public=entreprise.id_public
            )
        else:
            message_error_sans_html(
                request,
                "Les informations de l'entreprise n'ont pas été mises à jour car le formulaire contient des erreurs.",
            )
    else:
        date_cloture_exercice_par_defaut = date(date.today().year - 1, 12, 31)
        if (
            caracs := entreprise.dernieres_caracteristiques_qualifiantes
            or entreprise.dernieres_caracteristiques
        ):
            infos_entreprise = {
                "date_cloture_exercice": caracs.date_cloture_exercice
                or date_cloture_exercice_par_defaut,
                "effectif": caracs.effectif,
                "effectif_securite_sociale": caracs.effectif_securite_sociale,
                "effectif_outre_mer": caracs.effectif_outre_mer,
                "tranche_chiffre_affaires": caracs.tranche_chiffre_affaires,
                "tranche_bilan": caracs.tranche_bilan,
                "est_cotee": entreprise.est_cotee,
                "est_interet_public": entreprise.est_interet_public,
                "appartient_groupe": entreprise.appartient_groupe,
                "effectif_groupe": caracs.effectif_groupe,
                "effectif_groupe_france": caracs.effectif_groupe_france,
                "est_societe_mere": entreprise.est_societe_mere,
                "societe_mere_en_france": entreprise.societe_mere_en_france,
                "comptes_consolides": entreprise.comptes_consolides,
                "tranche_chiffre_affaires_consolide": caracs.tranche_chiffre_affaires_consolide,
                "tranche_bilan_consolide": caracs.tranche_bilan_consolide,
                "bdese_accord": caracs.bdese_accord,
                "tranche_consommation_energie_finale": caracs.tranche_consommation_energie_finale,
            }
        else:
            try:
                infos_entreprise = api.infos_entreprise.infos_entreprise(
                    entreprise.siren, donnees_financieres=True
                )
                if infos_entreprise["tranche_chiffre_affaires_consolide"]:
                    infos_entreprise["appartient_groupe"] = True
                    infos_entreprise["comptes_consolides"] = True
            except APIError:
                infos_entreprise = {}
            if "date_cloture_exercice" not in infos_entreprise:
                infos_entreprise["date_cloture_exercice"] = (
                    date_cloture_exercice_par_defaut
                )
        form = EntrepriseQualificationForm(
            initial=infos_entreprise, entreprise=entreprise
        )

    return render(
        request,
        "entreprises/qualification.html",
        context={"entreprise": entreprise, "form": form},
    )


def recherche_entreprise(request):
    nombre_resultats = 0
    entreprises = []
    erreur_recherche_entreprise = None
    try:
        recherche = request.GET["recherche"]
    except KeyError as e:
        raise BadRequest() from e
    if recherche == settings.SIREN_ENTREPRISE_TEST:
        nombre_resultats = 1
        entreprises = [
            {
                "siren": settings.SIREN_ENTREPRISE_TEST,
                "denomination": "ENTREPRISE TEST",
                "activite": "Cultures non permanentes",
            }
        ]
    elif len(recherche) >= 3:
        try:
            resultats = api.infos_entreprise.recherche_par_nom_ou_siren(recherche)
            nombre_resultats = resultats["nombre_resultats"]
            entreprises = resultats["entreprises"]
        except APIError as e:
            erreur_recherche_entreprise = str(e)
    return render(
        request,
        "fragments/resultats_recherche_entreprise.html",
        context={
            "nombre_resultats": nombre_resultats,
            "entreprises": entreprises,
            "erreur_recherche_entreprise": erreur_recherche_entreprise,
            "recherche": recherche,
            "htmx_fragment_view_name": request.GET.get("htmx_fragment_view_name"),
        },
    )


@login_required
def identification_entreprise(request):
    initial = {}
    if code_pays := request.GET.get("code_pays"):
        initial["code_pays"] = code_pays
    form = EntrepriseAttachForm(initial=initial, est_francais=request.user.est_francais)
    return render(
        request,
        "fragments/identification_entreprise.html",
        context={"form": form},
    )


def preremplissage_siren(request):
    form = PreremplissageSirenForm(request.GET)
    return render(
        request,
        "fragments/siren_field.html",
        context={"form": form},
    )
