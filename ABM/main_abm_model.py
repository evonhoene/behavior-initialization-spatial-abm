"""
Spatial agent-based model (ABM) of infectious disease spread: main script.

Adapted from the ABM of Atwal et al. (2026), in which daily activities follow NHTS trip
chains and destinations are chosen using LODES and Advan data. The only changes made for
this study are:
    1. agents are read from the synthetic populations of this study, and
    2. each agent carries a vaccination status (column `vaccinated` in the population file);
       vaccinated agents are infected with probability `infection_chance_with_vaccine`
       (0 in the study, i.e. complete protection) instead of `infection_chance`.

Each tick is one hour. At every tick, each agent
    - moves to its next destination when its current activity ends (nhts_schedule), and
    - meets up to round(log2(n)) other agents at its current location, where n is the number
      of agents there; an infectious agent infects each susceptible contact with probability
      infection_chance (disease_spread).
The disease states and durations are defined in human_agent/disease.py.

Run (from the main repository folder; see ABM/README.md):
    mpirun -n <processes> python ABM/main_abm_model.py ABM/config/config_synthesized.yaml
Each run writes one agent log: one row per agent per tick with the columns
tick, agent_id, disease_state, x, y, n_infected, agents_contacted.

Requirements: Python 3, MPI, mpi4py, repast4py, numpy, pandas, PyYAML.
"""
import ast
import json
import logging as pylog          # imported under another name; Repast4Py has its own "logging"
import os
import sys
from datetime import datetime, timedelta
from typing import Dict, Tuple

import numpy as np
import pandas as pd
from mpi4py import MPI
from repast4py import context as ctx
from repast4py import logging, parameters, schedule, space
from repast4py.space import DiscretePoint as dpt

# Local modules (ABM/human_agent/)
sys.path.append(os.path.dirname(__file__))
from human_agent.human_agent import Human, Human_Config
from human_agent import disease

agent_tuple_cache = {}
log = pylog.getLogger(__name__)

# All agents seeded as infectious at the start live in this census tract
SEED_TRACT = 51059440800


def restore_agent(agent_tuple: Tuple):
    """Re-create (or update) an agent that has moved to this MPI process. Used by Repast4Py
    when agents are synchronized across processes."""
    uid = agent_tuple[0]
    if uid in agent_tuple_cache:
        agent = agent_tuple_cache[uid]
    else:
        agent = Human(uid[0], uid[1], uid[2])           # (agent_id, agent_type, rank)
        agent_tuple_cache[uid] = agent
    agent.set_cfg(agent_tuple[1])
    return agent


class Model:
    """
    Sets up the simulation (schedule, input data, agents and spatial grid) and runs it.

    Args:
        comm: the MPI communicator over which the model is distributed.
        params: the simulation parameters (from the config file).
    """

    def __init__(self, comm: MPI.Intracomm, params: Dict):
        log.info('Initialising Repast model...')

        # --- Schedule: run step() every tick from tick 1 until `stop.at` ---------------------
        self.runner = schedule.init_schedule_runner(comm)
        self.runner.schedule_repeating_event(1, 1, self.step)
        self.runner.schedule_stop(params['stop.at'])
        self.runner.schedule_end_event(self.end_sim)
        self.rank = comm.Get_rank()

        # --- Input data (file paths in the config file) --------------------------------------
        self.load_buildings_dict()     # all buildings (homes, workplaces, schools, POIs)
        self.load_dwell_time()         # time spent at each activity, per NHTS respondent
        self.load_restaurants()        # destination weights by home census tract (Advan)
        self.load_recreations()
        self.load_errands()
        self.load_hospitals()
        self.building_ids = list(self.dbuildings.keys())

        # --- Transmission parameters ----------------------------------------------------------
        self.infection_chance = params['infection_chance']                    # unvaccinated
        self.infection_chance_with_vaccine = params['infection_chance_with_vaccine']  # vaccinated

        # --- Spatial grid covering the study area (projected coordinates) ---------------------
        # BoundingBox(xmin, x extent, ymin, y extent); agents cannot leave the area, and
        # several agents can share a grid cell (i.e. a building).
        coords = [1578015, 43715, 1893069, 44225]
        self.context = ctx.SharedContext(comm)
        box = space.BoundingBox(coords[0], coords[1], coords[2], coords[3], 0, 0)
        self.grid = space.SharedGrid(name='grid', bounds=box, borders=space.BorderType.Sticky,
                                     occupancy=space.OccupancyType.Multiple, buffer_size=10,
                                     comm=comm)
        self.context.add_projection(self.grid)

        # --- Agent log (one CSV per run; ".csv" is added to agent_log_file) -------------------
        log_file = params['agent_log_file'] + '.csv'
        self.agent_logger = logging.TabularLogger(
            comm, log_file,
            ['tick', 'agent_id', 'disease_state', 'x', 'y', 'n_infected', 'agents_contacted'])

        # --- Split the agents evenly across the MPI processes ---------------------------------
        n_agents = params['pop_size']
        world_size = comm.Get_size()
        humans_per_rank = int(n_agents / world_size)
        remaining_humans = n_agents % world_size
        if self.rank < remaining_humans:
            humans_per_rank += 1
        first_id = self.rank * humans_per_rank            # first agent ID on this process
        if remaining_humans > 0 and self.rank >= remaining_humans:
            first_id += remaining_humans

        # --- Agents seeded as infectious ------------------------------------------------------
        # A fixed share of agent IDs (infectious_start_rate) is drawn with a fixed seed (42), so
        # the same IDs are drawn in every run; only those living in SEED_TRACT are then kept as
        # infectious (see below). This gave 95 initially infectious agents in the study.
        rng = np.random.default_rng(seed=42)
        init_infected = rng.choice(n_agents, int(n_agents * params['infectious_start_rate']))
        init_infected = np.isin(np.arange(n_agents), init_infected)
        infectious_count = init_infected.sum()

        # --- Read this process's agents from the synthetic population file -------------------
        # Columns: agent_id, nhts_id, agent_type, census_tract, trip_chain, vaccinated
        with open(params['input_agents']) as file:
            next(file)                                    # skip header
            for input_agent in range(0, first_id + humans_per_rank):
                if input_agent < first_id:
                    next(file)                            # agent handled by another process
                else:
                    input_line = file.readline()
                    fields = input_line.split('[')[0].split(',')
                    human_id = int(fields[0])
                    nhts_id = int(fields[1])
                    agent_type = int(fields[2])
                    census_tract = int(fields[3])
                    trip_chain = ast.literal_eval("[" + input_line.split('[')[1].split(']')[0] + "]")
                    vaccinated = int(input_line.split(']')[1].split(',')[1].strip())

                    # Only agents living in SEED_TRACT can start infectious
                    if census_tract != SEED_TRACT:
                        init_infected[human_id] = False
                        infectious_count = infectious_count - 1
                    self.add_human_agent_v2(human_id, nhts_id, trip_chain, census_tract,
                                            agent_type, init_infected[human_id], vaccinated)

        # --- Simulation clock: each tick is 60 minutes ---------------------------------------
        self.tick_duration = 60
        self.sim_start = datetime.strptime('01/01/24 00:00:00', '%m/%d/%y %H:%M:%S')
        self.current_time = self.sim_start

    # -------------------------------------------------------------------------------------
    # Input data
    # -------------------------------------------------------------------------------------
    def load_buildings_dict(self):
        """Buildings: {bldg_id: {"type": building type, "pos": (x, y) centroid}}."""
        dframe = pd.read_csv(params['input_buildings'])
        self.dbuildings = {dframe.iloc[i]['bldg_id']:
                           {"type": dframe.iloc[i]['bldg_type'],
                            "pos": np.array([dframe.iloc[i]['x_centroid'],
                                             dframe.iloc[i]['y_centroid']], dtype=int)}
                           for i in dframe.T}

    def load_dwell_time(self):
        """Dwell times: {nhts_id: [minutes at each activity in the trip chain]}."""
        with open(params['input_dwell_time'], "r") as json_file:
            dwell_time = json.load(json_file)
        self.dwell_time = {int(k): v for k, v in dwell_time.items()}

    @staticmethod
    def _load_destination_weights(path):
        """Destination weights: {census tract: (building IDs, probabilities)}."""
        with open(path, "r") as json_file:
            weights = json.load(json_file)
        return {int(k): (np.array(v[0]), np.array(v[1])) for k, v in weights.items()}

    def load_restaurants(self):
        self.restaurants = self._load_destination_weights(params['input_restaurants'])

    def load_recreations(self):
        self.recreations = self._load_destination_weights(params['input_recreations'])

    def load_errands(self):
        self.errands = self._load_destination_weights(params['input_errands'])

    def load_hospitals(self):
        self.hospitals = self._load_destination_weights(params['input_hospitals'])

    # -------------------------------------------------------------------------------------
    # Agents
    # -------------------------------------------------------------------------------------
    def add_human_agent_v2(self, human_id, nhts_id, trip_chain, census_tract, agent_type,
                           init_infected, vaccinated):
        """Create an agent and place it at its home (the last destination of its trip chain)."""
        home_id = trip_chain[-1]
        start_minutes = self.dwell_time[nhts_id][0]           # time at home before first trip
        building = self.dbuildings[home_id]
        pt = dpt(building["pos"][0], building["pos"][1])
        human = Human(human_id, agent_type, self.rank)
        human.set_cfg(Human_Config().rand_factory(pt.x, pt.y, home_id, nhts_id, trip_chain,
                                                  census_tract, vaccinated, start_minutes,
                                                  init_infected, params))
        self.context.add(human)
        self.grid.move(human, pt)

    def nhts_schedule(self, human):
        """Move the agent to its next destination when its current activity has ended.
        Fixed destinations (home, work, school) are building IDs in the trip chain; for
        restaurants, recreation, errands and hospitals a building is drawn using the Advan
        weights of the agent's home census tract."""
        if human.trip_end_datetime <= self.current_time:
            next_trip = human.trip_chain[human.trip_num]
            if next_trip == 'restaurants':
                ct_blgs = self.restaurants[human.census_tract]
                next_trip = np.random.choice(ct_blgs[0], p=ct_blgs[1])
            elif next_trip == 'recreation':
                ct_blgs = self.recreations[human.census_tract]
                next_trip = np.random.choice(ct_blgs[0], p=ct_blgs[1])
            elif next_trip == 'errands':
                ct_blgs = self.errands[human.census_tract]
                next_trip = np.random.choice(ct_blgs[0], p=ct_blgs[1])
            elif next_trip == 'hospitals':
                ct_blgs = self.hospitals[human.census_tract]
                next_trip = np.random.choice(ct_blgs[0], p=ct_blgs[1])

            dwell_time = self.dwell_time[human.nhts_id][human.trip_num + 1]
            human.trip_end_datetime = self.current_time + timedelta(minutes=dwell_time)
            self.go_to_place(human, next_trip)
            human.trip_num += 1
            if human.trip_num == len(human.trip_chain):  # end of the day: start the chain again
                human.trip_num = 0

    def go_to_place(self, human, place_id):
        """Move the agent to the centroid of building `place_id`."""
        next_bldg = self.dbuildings[place_id]
        human.move_coords(self, next_bldg["pos"][0], next_bldg["pos"][1])

    def disease_spread(self, human):
        """Contacts and transmission for one agent at its current location, then disease
        progression.

        The agent meets up to round(log2(n)) of the n agents at its location, taken in the
        grid's fixed order. If the agent is infectious, each contact is infected with
        probability infection_chance, or infection_chance_with_vaccine if the contact is
        vaccinated; only susceptible contacts change state (to Exposed).

        Note: `infected_counter` (logged as n_infected) counts successful transmission draws,
        including draws for contacts that were not susceptible. It is not used in any result.
        """
        pt = model.grid.get_location(human)
        n_at_place = model.grid.get_num_agents(pt)
        n_potential_agents = round(np.log2(n_at_place))       # maximum number of contacts

        agents_counter = 0
        for other_agent in self.grid.get_agents(pt):
            if agents_counter >= n_potential_agents:
                break
            if other_agent.id != human.id:
                human.unique_contacts.append(other_agent.id)
                agents_counter += 1
                if human.disease_state is disease.Disease_State.INFECTIOUS:
                    chance = (self.infection_chance_with_vaccine if other_agent.vaccinated == 1
                              else self.infection_chance)
                    if np.random.rand() < chance:
                        if human.count_infected:
                            human.infected_counter += 1
                        if other_agent.disease_state == disease.Disease_State.SUSCEPTIBLE:
                            disease.become_exposed(other_agent, params)

        # Disease progression (Exposed -> Infectious -> Recovered -> Susceptible)
        if human.disease_state is not disease.Disease_State.SUSCEPTIBLE:
            disease.check_disease_state(human, params)
        if human.disease_state is disease.Disease_State.RECOVERED:
            human.count_infected = False

    # -------------------------------------------------------------------------------------
    # Simulation loop
    # -------------------------------------------------------------------------------------
    def step(self):
        """One tick: advance the clock, move agents, synchronize processes, spread disease,
        and write the agent log."""
        if MPI.COMM_WORLD.Get_rank() == 0:
            log.info(f"  - tick: {self.runner.schedule.tick}")
        self.current_time = self.current_time + timedelta(minutes=self.tick_duration)

        for human in self.context.agents():
            human.timestamp = self.current_time
            self.nhts_schedule(human)

        self.context.synchronize(restore_agent)
        for human in self.context.agents():
            self.disease_spread(human)
        self.log_human_agents()

    def log_human_agents(self):
        """Write one row per agent for this tick, then clear its contact list."""
        for human in self.context.agents():
            self.agent_logger.log_row(self.runner.schedule.tick, human.id, human.disease_state,
                                      human.current_x, human.current_y, human.infected_counter,
                                      human.unique_contacts)
            human.unique_contacts = []
        self.agent_logger.write()

    def start(self):
        self.runner.execute()

    def end_sim(self):
        log.info('Cleaning up simulation...')
        self.agent_logger.close()


def setup_logging(params):
    pylog.basicConfig(level='INFO',
                      format='%(asctime)s %(relativeCreated)6d %(threadName)s ::%(levelname)-8s %(message)s')
    return pylog.getLogger()


def run(params: Dict):
    global model
    model = Model(MPI.COMM_WORLD, params)
    model.start()


if __name__ == "__main__":
    # Usage: python main_abm_model.py <config.yaml> ['{"parameter": value, ...}']
    # The optional JSON string overrides config values (used by run_batch.slurm to give each
    # run its own agent_log_file).
    parser = parameters.create_args_parser()
    args = parser.parse_args()
    params = parameters.init_params(args.parameters_file, args.parameters)
    setup_logging(params)
    run(params)
    log.info('==END==')
