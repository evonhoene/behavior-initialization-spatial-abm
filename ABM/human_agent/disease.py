"""
Disease dynamics of the spatial ABM.

Defines the four disease states (SEIRS) and how an agent moves between them.
Transmission itself happens in Model.disease_spread() in main_abm_model.py; this module only
sets an agent's state and how long it stays in that state.

State durations are drawn from uniform distributions whose bounds (in days) are set in the
config file (exposed_duration, infection_duration, immunity_duration):
    Susceptible -> Exposed      when infected by an infectious contact
    Exposed     -> Infectious   after exposed_duration days      (1-2 days in the study)
    Infectious  -> Recovered    after infection_duration days    (1-5 days)
    Recovered   -> Susceptible  after immunity_duration days     (10-20 days)

This module is unchanged in behaviour from the model of Atwal et al. (2026); only comments
were added.
"""
import ast
import datetime
import logging as pylog          # imported under another name; Repast4Py has its own "logging"
import random as rndm
from enum import Enum

log = pylog.getLogger(__name__)


class Disease_State(str, Enum):
    """The four disease states. The string values are written to the agent log."""
    SUSCEPTIBLE = "Susceptible"
    EXPOSED = "Exposed"
    INFECTIOUS = "Infectious"
    RECOVERED = "Recovered"


def become_exposed(agent, params):
    """Infected but not yet infectious: set the state and when the exposed period ends."""
    bounds = ast.literal_eval(params['exposed_duration'])          # e.g. "(1,2)" -> (1, 2)
    exposed_days = rndm.uniform(bounds[0], bounds[1])
    agent.disease_end_datetime = agent.timestamp + datetime.timedelta(days=exposed_days)
    agent.disease_state = Disease_State.EXPOSED
    return agent


def become_infected(agent, params):
    """Exposed -> Infectious: set the state and when the infectious period ends."""
    bounds = ast.literal_eval(params['infection_duration'])
    infection_days = rndm.uniform(bounds[0], bounds[1])
    agent.disease_end_datetime = agent.timestamp + datetime.timedelta(days=infection_days)
    agent.disease_state = Disease_State.INFECTIOUS
    return agent


def become_recovered(agent, params):
    """Infectious -> Recovered (temporarily immune): set the state and when immunity ends."""
    bounds = ast.literal_eval(params['immunity_duration'])
    immunity_days = rndm.uniform(bounds[0], bounds[1])
    agent.disease_end_datetime = agent.timestamp + datetime.timedelta(days=immunity_days)
    agent.disease_state = Disease_State.RECOVERED
    return agent


def become_susceptible(agent, params):
    """Recovered -> Susceptible: immunity has ended and the agent can be infected again."""
    agent.disease_end_datetime = agent.timestamp
    agent.disease_state = Disease_State.SUSCEPTIBLE
    return agent


def check_disease_state(agent, params):
    """Move the agent to its next disease state once the current state's end time has passed.
    Called every tick for agents that are not susceptible."""
    if agent.disease_end_datetime < agent.timestamp:
        if agent.disease_state == Disease_State.EXPOSED:
            return become_infected(agent, params)
        if agent.disease_state == Disease_State.INFECTIOUS:
            return become_recovered(agent, params)
        if agent.disease_state == Disease_State.RECOVERED:
            return become_susceptible(agent, params)
    else:
        return agent
