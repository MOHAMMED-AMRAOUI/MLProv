-- Empty MLProv provenance catalog. Use only in a NEW, EMPTY review database.

START TRANSACTION;

CREATE SCHEMA "public" AUTHORIZATION "monetdb";
ALTER USER "monetdb" SET SCHEMA "public";
SET SCHEMA "public";

CREATE SEQUENCE "public"."att_id_seq" AS INTEGER START WITH 1;

CREATE SEQUENCE "public"."dd_id_seq" AS INTEGER START WITH 1;

CREATE SEQUENCE "public"."df_id_seq" AS INTEGER START WITH 1;

CREATE SEQUENCE "public"."ds_id_seq" AS INTEGER START WITH 1;

CREATE SEQUENCE "public"."dt_id_seq" AS INTEGER START WITH 1;

CREATE SEQUENCE "public"."ecombination_id_seq" AS INTEGER START WITH 1;

CREATE SEQUENCE "public"."extractor_id_seq" AS INTEGER START WITH 1;

CREATE SEQUENCE "public"."file_id_seq" AS INTEGER START WITH 1;

CREATE SEQUENCE "public"."performance_id_seq" AS INTEGER START WITH 1;

CREATE SEQUENCE "public"."program_id_seq" AS INTEGER START WITH 1;

CREATE SEQUENCE "public"."task_id_seq" AS INTEGER START WITH 1;

CREATE SEQUENCE "public"."version_id_seq" AS INTEGER START WITH 1;

CREATE TABLE "public"."dataflow" (
	"id"  INTEGER       NOT NULL,
	"tag" VARCHAR(50)   NOT NULL,
	CONSTRAINT "dataflow_id_pkey" PRIMARY KEY ("id")
);

CREATE TABLE "public"."dataflow_version" (
	"version" INTEGER       NOT NULL,
	"df_id"   INTEGER       NOT NULL,
	CONSTRAINT "dataflow_version_version_pkey" PRIMARY KEY ("version")
);

CREATE TABLE "public"."data_transformation" (
	"id"    INTEGER       NOT NULL,
	"df_id" INTEGER       NOT NULL,
	"tag"   VARCHAR(50)   NOT NULL,
	CONSTRAINT "data_transformation_id_pkey" PRIMARY KEY ("id")
);

CREATE TABLE "public"."program" (
	"id"    INTEGER       NOT NULL,
	"df_id" INTEGER       NOT NULL,
	"name"  VARCHAR(200)  NOT NULL,
	"path"  VARCHAR(500)  NOT NULL,
	CONSTRAINT "program_id_pkey" PRIMARY KEY ("id")
);

CREATE TABLE "public"."use_program" (
	"dt_id"      INTEGER       NOT NULL,
	"program_id" INTEGER       NOT NULL,
	CONSTRAINT "use_program_dt_id_program_id_pkey" PRIMARY KEY ("dt_id", "program_id")
);

CREATE TABLE "public"."data_set" (
	"id"    INTEGER       NOT NULL,
	"df_id" INTEGER       NOT NULL,
	"tag"   VARCHAR(50)   NOT NULL,
	CONSTRAINT "data_set_id_pkey" PRIMARY KEY ("id")
);

CREATE TABLE "public"."data_dependency" (
	"id"             INTEGER       NOT NULL,
	"previous_dt_id" INTEGER,
	"next_dt_id"     INTEGER,
	"ds_id"          INTEGER       NOT NULL,
	CONSTRAINT "data_dependency_id_pkey" PRIMARY KEY ("id")
);

CREATE TABLE "public"."extractor" (
	"id"        INTEGER       NOT NULL,
	"ds_id"     INTEGER       NOT NULL,
	"tag"       VARCHAR(20)   NOT NULL,
	"cartridge" VARCHAR(20)   NOT NULL,
	"extension" VARCHAR(20)   NOT NULL,
	CONSTRAINT "extractor_id_pkey" PRIMARY KEY ("id")
);

CREATE TABLE "public"."extractor_combination" (
	"id"           INTEGER       NOT NULL,
	"ds_id"        INTEGER       NOT NULL,
	"outer_ext_id" INTEGER       NOT NULL,
	"inner_ext_id" INTEGER       NOT NULL,
	"keys"         VARCHAR(100)  NOT NULL,
	"key_types"    VARCHAR(100)  NOT NULL,
	CONSTRAINT "extractor_combination_id_pkey" PRIMARY KEY ("id")
);

CREATE TABLE "public"."attribute" (
	"id"           INTEGER       NOT NULL,
	"ds_id"        INTEGER       NOT NULL,
	"extractor_id" INTEGER,
	"name"         VARCHAR(30),
	"type"         VARCHAR(15),
	CONSTRAINT "attribute_id_pkey" PRIMARY KEY ("id")
);

CREATE TABLE "public"."task" (
	"id"                 INTEGER       NOT NULL,
	"identifier"         INTEGER       NOT NULL,
	"df_version"         INTEGER       NOT NULL,
	"dt_id"              INTEGER       NOT NULL,
	"status"             VARCHAR(10),
	"workspace"          VARCHAR(500),
	"computing_resource" VARCHAR(100),
	"output_msg"         CHARACTER LARGE OBJECT,
	"error_msg"          CHARACTER LARGE OBJECT,
	CONSTRAINT "task_id_pkey" PRIMARY KEY ("id")
);

CREATE TABLE "public"."file" (
	"id"      INTEGER       NOT NULL,
	"task_id" INTEGER       NOT NULL,
	"name"    VARCHAR(200)  NOT NULL,
	"path"    VARCHAR(500)  NOT NULL,
	CONSTRAINT "file_id_pkey" PRIMARY KEY ("id")
);

CREATE TABLE "public"."performance" (
	"id"          INTEGER       NOT NULL,
	"task_id"     INTEGER       NOT NULL,
	"subtask_id"  INTEGER,
	"method"      VARCHAR(30)   NOT NULL,
	"description" VARCHAR(200),
	"starttime"   VARCHAR(30),
	"endtime"     VARCHAR(30),
	"invocation"  CHARACTER LARGE OBJECT,
	CONSTRAINT "performance_id_pkey" PRIMARY KEY ("id")
);

ALTER TABLE "public"."dataflow" ALTER COLUMN "id" SET DEFAULT next value for "public"."df_id_seq";

ALTER TABLE "public"."dataflow_version" ALTER COLUMN "version" SET DEFAULT next value for "public"."version_id_seq";

ALTER TABLE "public"."data_transformation" ALTER COLUMN "id" SET DEFAULT next value for "public"."dt_id_seq";

ALTER TABLE "public"."program" ALTER COLUMN "id" SET DEFAULT next value for "public"."program_id_seq";

ALTER TABLE "public"."data_set" ALTER COLUMN "id" SET DEFAULT next value for "public"."ds_id_seq";

ALTER TABLE "public"."data_dependency" ALTER COLUMN "id" SET DEFAULT next value for "public"."dd_id_seq";

ALTER TABLE "public"."extractor" ALTER COLUMN "id" SET DEFAULT next value for "public"."extractor_id_seq";

ALTER TABLE "public"."extractor_combination" ALTER COLUMN "id" SET DEFAULT next value for "public"."ecombination_id_seq";

ALTER TABLE "public"."attribute" ALTER COLUMN "id" SET DEFAULT next value for "public"."att_id_seq";

ALTER TABLE "public"."task" ALTER COLUMN "id" SET DEFAULT next value for "public"."task_id_seq";

ALTER TABLE "public"."file" ALTER COLUMN "id" SET DEFAULT next value for "public"."file_id_seq";

ALTER TABLE "public"."performance" ALTER COLUMN "id" SET DEFAULT next value for "public"."performance_id_seq";

ALTER TABLE "public"."attribute" ADD CONSTRAINT "attribute_ds_id_fkey" FOREIGN KEY ("ds_id") REFERENCES "public"."data_set" ("id") ON DELETE CASCADE ON UPDATE CASCADE;

ALTER TABLE "public"."attribute" ADD CONSTRAINT "attribute_extractor_id_fkey" FOREIGN KEY ("extractor_id") REFERENCES "public"."extractor" ("id") ON DELETE CASCADE ON UPDATE CASCADE;

ALTER TABLE "public"."data_dependency" ADD CONSTRAINT "data_dependency_ds_id_fkey" FOREIGN KEY ("ds_id") REFERENCES "public"."data_set" ("id") ON DELETE CASCADE ON UPDATE CASCADE;

ALTER TABLE "public"."data_dependency" ADD CONSTRAINT "data_dependency_next_dt_id_fkey" FOREIGN KEY ("next_dt_id") REFERENCES "public"."data_transformation" ("id") ON DELETE CASCADE ON UPDATE CASCADE;

ALTER TABLE "public"."data_dependency" ADD CONSTRAINT "data_dependency_previous_dt_id_fkey" FOREIGN KEY ("previous_dt_id") REFERENCES "public"."data_transformation" ("id") ON DELETE CASCADE ON UPDATE CASCADE;

ALTER TABLE "public"."data_set" ADD CONSTRAINT "data_set_df_id_fkey" FOREIGN KEY ("df_id") REFERENCES "public"."dataflow" ("id") ON DELETE CASCADE ON UPDATE CASCADE;

ALTER TABLE "public"."data_transformation" ADD CONSTRAINT "data_transformation_df_id_fkey" FOREIGN KEY ("df_id") REFERENCES "public"."dataflow" ("id") ON DELETE CASCADE ON UPDATE CASCADE;

ALTER TABLE "public"."dataflow_version" ADD CONSTRAINT "dataflow_version_df_id_fkey" FOREIGN KEY ("df_id") REFERENCES "public"."dataflow" ("id") ON DELETE CASCADE ON UPDATE CASCADE;

ALTER TABLE "public"."extractor" ADD CONSTRAINT "extractor_ds_id_fkey" FOREIGN KEY ("ds_id") REFERENCES "public"."data_set" ("id") ON DELETE CASCADE ON UPDATE CASCADE;

ALTER TABLE "public"."extractor_combination" ADD CONSTRAINT "extractor_combination_ds_id_fkey" FOREIGN KEY ("ds_id") REFERENCES "public"."data_set" ("id") ON DELETE CASCADE ON UPDATE CASCADE;

ALTER TABLE "public"."extractor_combination" ADD CONSTRAINT "extractor_combination_inner_ext_id_fkey" FOREIGN KEY ("inner_ext_id") REFERENCES "public"."extractor" ("id") ON DELETE CASCADE ON UPDATE CASCADE;

ALTER TABLE "public"."extractor_combination" ADD CONSTRAINT "extractor_combination_outer_ext_id_fkey" FOREIGN KEY ("outer_ext_id") REFERENCES "public"."extractor" ("id") ON DELETE CASCADE ON UPDATE CASCADE;

ALTER TABLE "public"."file" ADD CONSTRAINT "file_task_id_fkey" FOREIGN KEY ("task_id") REFERENCES "public"."task" ("id") ON DELETE CASCADE ON UPDATE CASCADE;

ALTER TABLE "public"."performance" ADD CONSTRAINT "performance_task_id_fkey" FOREIGN KEY ("task_id") REFERENCES "public"."task" ("id") ON DELETE CASCADE ON UPDATE CASCADE;

ALTER TABLE "public"."program" ADD CONSTRAINT "program_df_id_fkey" FOREIGN KEY ("df_id") REFERENCES "public"."dataflow" ("id") ON DELETE CASCADE ON UPDATE CASCADE;

ALTER TABLE "public"."task" ADD CONSTRAINT "task_df_version_fkey" FOREIGN KEY ("df_version") REFERENCES "public"."dataflow_version" ("version") ON DELETE CASCADE ON UPDATE CASCADE;

ALTER TABLE "public"."task" ADD CONSTRAINT "task_dt_id_fkey" FOREIGN KEY ("dt_id") REFERENCES "public"."data_transformation" ("id") ON DELETE CASCADE ON UPDATE CASCADE;

ALTER TABLE "public"."use_program" ADD CONSTRAINT "use_program_dt_id_fkey" FOREIGN KEY ("dt_id") REFERENCES "public"."data_transformation" ("id") ON DELETE CASCADE ON UPDATE CASCADE;

ALTER TABLE "public"."use_program" ADD CONSTRAINT "use_program_program_id_fkey" FOREIGN KEY ("program_id") REFERENCES "public"."program" ("id") ON DELETE CASCADE ON UPDATE CASCADE;

create function insertdataflow (v_tag varchar(50))
returns integer
begin
 declare v_df_id integer;
 select df.id into v_df_id from dataflow df where df.tag=v_tag;
 if(v_df_id is null) then
 select next value for "df_id_seq" into v_df_id;
 insert into dataflow(id,tag) values (v_df_id,v_tag);
 end if;
 return v_df_id;
end;
create function insertdataflowversion (vdf_id integer)
returns integer
begin
 declare version_id integer;
 select next value for "version_id_seq" into version_id;
 insert into dataflow_version(version,df_id) values (version_id,vdf_id);
 return version_id;
end;
create function insertdatatransformation (vdf_id integer, vtag varchar(50))
returns integer
begin
 declare vdt_id integer;
 select id into vdt_id from data_transformation where df_id = vdf_id and tag = vtag;
 if(vdt_id is null) then
 select next value for "dt_id_seq" into vdt_id;
 insert into data_transformation(id,df_id,tag) values (vdt_id,vdf_id,vtag);
 end if;
 return vdt_id;
end;
create function insertprogram (vdf_id integer, vdt_id integer, vname varchar(200), vpath varchar(500))
returns integer
begin
 declare vprogram_id integer;
 select id into vprogram_id from program p where df_id = vdf_id and name = vname and path = vpath;
 if(vprogram_id is null) then
 select next value for "program_id_seq" into vprogram_id;
 insert into program(id,df_id,name,path) values (vprogram_id,vdf_id,vname,vpath);
 end if;
 insert into use_program(dt_id,program_id) values (vdt_id,vprogram_id);
 return vprogram_id;
end;
create function insertdataset (vdf_id integer, vdt_id integer, vdep_dt_id integer, vtag varchar(500), vtype varchar(10))
returns integer
begin
 declare vds_id integer;
 select id into vds_id from data_set ds where df_id = vdf_id and tag = vtag;
 if(vds_id is null) then
 select next value for "ds_id_seq" into vds_id;
 insert into data_set(id,df_id,tag) values (vds_id,vdf_id,vtag);
 end if;
 if(vdep_dt_id is not null) then
 declare vdd_id integer;
 select ds_id into vdd_id from data_dependency
 where previous_dt_id = vdep_dt_id and next_dt_id = vdt_id and ds_id = vds_id;
 declare vid integer;
 select id into vid from data_dependency where previous_dt_id = vdep_dt_id and next_dt_id is null;
 if(vid is null) then
 if(vdd_id is null) then
 declare vdd_id integer;
 select next value for "dd_id_seq" into vdd_id;
 insert into data_dependency(id,previous_dt_id,next_dt_id,ds_id) values (vdd_id,vdep_dt_id,vdt_id,vds_id);
 end if;
 else
 update data_dependency set next_dt_id = vdt_id where id = vid;
 end if;
 else
 declare vdd_id integer;
 select next value for "dd_id_seq" into vdd_id;
 if(vtype like 'INPUT') then
 insert into data_dependency(id,previous_dt_id,next_dt_id,ds_id) values (vdd_id,null,vdt_id,vds_id);
 else
 insert into data_dependency(id,previous_dt_id,next_dt_id,ds_id) values (vdd_id,vdt_id,null,vds_id);
 end if;
 end if;
 return vds_id;
end;
create function insertattribute (dds_id integer, vextractor_id integer, vname varchar(30), vtype varchar(15))
returns integer
begin
 declare vid integer;
 select id into vid from attribute where ds_id=dds_id and name=vname;
 if(vid is null) then
 select next value for "att_id_seq" into vid;
 insert into attribute(id,ds_id,extractor_id,name,type) values (vid,dds_id,vextractor_id,vname,vtype);
 end if;
 return vid;
end;
create function inserttask (videntifier integer, vdf_tag varchar(50), vdt_tag varchar(50), vstatus varchar(10), vworkspace varchar(500), 
 vcomputing_resource varchar(100), voutput_msg text, verror_msg text)
returns integer
begin
 declare vid integer;
 declare vvstatus varchar(10);
 declare vdf_version integer;
 declare vdt_id integer;
 -- Use MAX(version) to ensure we only get one (the newest) scalar value
 select max(dfv.version) into vdf_version
 from dataflow df, dataflow_version dfv
 where df.id = dfv.df_id and df.tag = vdf_tag;
 -- Use the version we just found to get the specific transformation ID
 select dt.id into vdt_id
 from dataflow df, data_transformation dt
 where df.id = dt.df_id and df.tag = vdf_tag and dt.tag = vdt_tag;
 -- SELECT dfv.version, dt.id INTO vdf_version, vdt_id
 -- FROM dataflow df, data_transformation dt, dataflow_version as dfv
 -- WHERE df.id = dt.df_id AND dfv.df_id = df.id AND df.tag = vdf_tag AND dt.tag = vdt_tag;
 if((vdf_version is not null) and (vdt_id is not null)) then
 select t.id, t.status into vid, vvstatus
 from task t
 where t.df_version = vdf_version and t.dt_id = vdt_id and t.identifier = videntifier;
 if(vid is null) then
 select next value for "task_id_seq" into vid;
 insert into task(id,identifier,df_version,dt_id,status,workspace,computing_resource,output_msg,error_msg) 
 values (vid,videntifier,vdf_version,vdt_id,vstatus,vworkspace,vcomputing_resource,voutput_msg,verror_msg);
 else
 update task
 set status = vstatus, output_msg = voutput_msg, error_msg = verror_msg
 where identifier = videntifier and df_version = vdf_version and dt_id = vdt_id;
 end if;
 end if;
 return vid;
end;
create function insertfile (vtask_id integer, vname varchar(200), vpath varchar(500))
returns integer
begin
 declare vid integer;
 select id into vid from file where name=vname and path=vpath;
 if(vid is null) then
 select next value for "file_id_seq" into vid;
 insert into file(id,task_id,name,path) values (vid,vtask_id,vname,vpath);
 end if;
 return vid;
end;
create function insertperformance (vtask_id integer, vsubtask_id integer, vmethod varchar(30), vdescription varchar(200), vstarttime varchar(30), vendtime varchar(30), vinvocation text)
returns integer
begin
 declare vid integer;
 if(vsubtask_id is null) then
 select id into vid from performance where method=vmethod and task_id=vtask_id;
 else
 select id into vid from performance where method=vmethod and task_id=vtask_id and subtask_id=vsubtask_id;
 end if;
 
 if(vid is null) then
 select next value for "performance_id_seq" into vid;
 insert into performance(id,task_id,subtask_id,method,description,starttime,endtime,invocation) values (vid,vtask_id,vsubtask_id,vmethod,vdescription,vstarttime,vendtime,vinvocation);
 else
 update performance
 set endtime = vendtime, invocation = vinvocation
 where id = vid and endtime = 'null';
 end if;
 return vid;
end;
create function insertextractor (vtag varchar(20), vds_id integer, vcartridge varchar(20), vextension varchar(20))
returns integer
begin
 declare vid integer;
 select id into vid from extractor where tag = vtag and ds_id = vds_id and cartridge = vcartridge and extension = vextension;
 if(vid is null) then
 select next value for "extractor_id_seq" into vid;
 insert into extractor(id,ds_id,tag,cartridge,extension) values (vid,vds_id,vtag,vcartridge,vextension);
 end if;
 return vid;
end;
create function insertextractorcombination (vouter_ext_id integer, vinner_ext_id integer, vds_id integer, vkeys varchar(100), vkey_types varchar(100))
returns integer
begin
 declare vid integer;
 select id into vid from extractor_combination where outer_ext_id = vouter_ext_id and inner_ext_id = vinner_ext_id and ds_id = vds_id;
 if(vid is null) then
 select next value for "ecombination_id_seq" into vid;
 insert into extractor_combination(outer_ext_id,inner_ext_id,keys,key_types,ds_id) values (vouter_ext_id,vinner_ext_id,vkeys,vkey_types,vds_id);
 end if;
 return vid;
end;

COMMIT;
