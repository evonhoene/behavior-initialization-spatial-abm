"""
Human agent of the spatial ABM.

Human_Config holds everything an agent carries (location, home, trip chain, census tract,
vaccination status, disease state and timers); Human is the Repast4Py agent that holds a
copy of that configuration and can move on the grid.

This module is unchanged in behaviour from the model of Atwal et al. (2026), except that
agents carry a vaccination status (`vaccinated`, 0 or 1) read from the synthetic population
file. Only comments were added.
"""
import ast
import datetime
import logging as pylog          # imported under another name; Repast4Py has its own "logging"
import random as rndm
from dataclasses import dataclass, field
from typing import Tuple

import numpy as np
from repast4py import core
from repast4py.space import DiscretePoint as dpt

from . import disease

log = pylog.getLogger(__name__)


# ---------------------------------------------------------------------------
# 1) Agent data: a container for all of an agent's state variables
# ---------------------------------------------------------------------------
@dataclass
class Human_Config(object):
    """All state variables of a human agent."""
    current_x: float = 0.0
    current_y: float = 0.0
    home_id: float = 0.0                 # building ID of the agent's home
    trip_chain: list = field(default_factory=list)   # daily sequence of destinations (NHTS)
    trip_num: int = 0                    # position in the trip chain
    nhts_id: int = 0                     # NHTS respondent whose schedule the agent follows
    census_tract: int = 0                # home census tract
    vaccinated: int = 0                  # 1 = vaccinated (cannot be infected), 0 = not
    infected_counter: int = 0            # logged as n_infected (see main_abm_model.py)
    count_infected: bool = True
    unique_contacts: list = field(default_factory=list)   # contacts during the current tick
    disease_state: disease.Disease_State = field(default=disease.Disease_State.SUSCEPTIBLE)
    disease_end_datetime: datetime = datetime.datetime(2024, 1, 1)   # end of current state
    timestamp: datetime.datetime = datetime.datetime.fromisoformat('1970-01-01')  # current time
    trip_end_datetime: datetime = datetime.datetime(2024, 1, 1)      # end of current activity

    @classmethod
    def rand_factory(cls, x, y, home_id, nhts_id, trip_chain, census_tract, vaccinated,
                     start_minutes, init_infected, params):
        """Create the starting configuration of an agent at its home location (x, y)."""
        initial_timestamp = datetime.datetime.fromisoformat(params['start_time'])

        if init_infected:
            # Agents seeded as infectious: draw how long they stay infectious
            bounds = ast.literal_eval(params['infection_duration'])
            infection_days = rndm.uniform(bounds[0], bounds[1])
            disease_end_datetime = initial_timestamp + datetime.timedelta(days=infection_days)
            disease_state = disease.Disease_State.INFECTIOUS
        else:
            disease_state = disease.Disease_State.SUSCEPTIBLE
            disease_end_datetime = initial_timestamp

        # The first activity (at home) ends after the agent's first dwell time
        trip_end_datetime = initial_timestamp + datetime.timedelta(minutes=start_minutes)

        return cls(
            current_x=x,
            current_y=y,
            home_id=home_id,
            trip_chain=trip_chain,
            trip_num=0,
            nhts_id=nhts_id,
            vaccinated=vaccinated,
            census_tract=census_tract,
            disease_state=disease_state,
            disease_end_datetime=disease_end_datetime,
            timestamp=initial_timestamp,
            trip_end_datetime=trip_end_datetime,
            infected_counter=0,
            count_infected=True,
            unique_contacts=list(),
        )


# ---------------------------------------------------------------------------
# 2) Agent behaviour: the Repast4Py agent
# ---------------------------------------------------------------------------
class Human(core.Agent):

    OFFSETS = np.array([-1, 1])          # inherited from the original model; not used

    def __init__(self, local_id: int, agent_type: int, rank: int):
        super().__init__(id=local_id, type=agent_type, rank=rank)

    def set_cfg(self, agent_cfg):
        """Copy a Human_Config into the agent (used at creation and when agents are restored
        on another MPI process)."""
        self.current_x = agent_cfg.current_x
        self.current_y = agent_cfg.current_y
        self.home_id = agent_cfg.home_id
        self.trip_chain = agent_cfg.trip_chain
        self.trip_num = agent_cfg.trip_num
        self.nhts_id = agent_cfg.nhts_id
        self.vaccinated = agent_cfg.vaccinated
        self.census_tract = agent_cfg.census_tract
        self.disease_state = agent_cfg.disease_state
        self.disease_end_datetime = agent_cfg.disease_end_datetime
        self.timestamp = agent_cfg.timestamp
        self.trip_end_datetime = agent_cfg.trip_end_datetime
        self.infected_counter = agent_cfg.infected_counter
        self.count_infected = agent_cfg.count_infected
        self.unique_contacts = agent_cfg.unique_contacts

    def get_cfg(self):
        """Return the agent's current state as a Human_Config."""
        agent_cfg = Human_Config()
        agent_cfg.current_x = self.current_x
        agent_cfg.current_y = self.current_y
        agent_cfg.home_id = self.home_id
        agent_cfg.trip_chain = self.trip_chain
        agent_cfg.trip_num = self.trip_num
        agent_cfg.nhts_id = self.nhts_id
        agent_cfg.vaccinated = self.vaccinated
        agent_cfg.census_tract = self.census_tract
        agent_cfg.disease_state = self.disease_state
        agent_cfg.disease_end_datetime = self.disease_end_datetime
        agent_cfg.timestamp = self.timestamp
        agent_cfg.trip_end_datetime = self.trip_end_datetime
        agent_cfg.infected_counter = self.infected_counter
        agent_cfg.count_infected = self.count_infected
        agent_cfg.unique_contacts = self.unique_contacts
        return agent_cfg

    def save(self) -> Tuple:
        """Save the agent's state; used by Repast4Py to move agents between MPI processes."""
        return (self.uid, self.get_cfg())

    def move_coords(self, model, x, y):
        """Move the agent to grid point (x, y) and update its stored coordinates."""
        pt = model.grid.move(self, dpt(x, y))
        self.current_x, self.current_y = pt.x, pt.y
