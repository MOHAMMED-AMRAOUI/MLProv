package rest.server;

import di.enumeration.dbms.DBMS;
import di.enumeration.process.TransactionType;
import di.json.JSONReader;
import di.object.process.DaemonDI;
import di.object.process.Transaction;
import org.json.simple.JSONObject;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import process.background.ProvenanceQueue;
import rest.config.PDEHandler;

/**
 *
 * @author vitor
 */
@RestController
@RequestMapping("/pde")
public class PDEController {

    @Autowired
    private PDEHandler pdeHandler;

    @Autowired
    private DaemonDI daemonDI;

    @PostMapping(value = "/dataflow")
    public String dataflow(@RequestBody String message) {
        daemonDI.transactionsGenerated++;
        
        long parsingStart;
        long parsingEnd;
        long generationStart;
        long generationEnd;
        long queueingStart;
        long queueingEnd;

        parsingStart = System.currentTimeMillis();
        JSONObject dataflow = pdeHandler.runDataflowFunctions(message);
        parsingEnd = System.currentTimeMillis();

        generationStart = System.currentTimeMillis();
        Transaction dfTransaction = JSONReader.generationDataflowTransaction(pdeHandler.getDataflowFileName(), pdeHandler.getPath(), dataflow, DBMS.MONETDB);
        generationEnd = System.currentTimeMillis();

        dfTransaction.parsingStart = parsingStart;
        dfTransaction.parsingEnd = parsingEnd;
        dfTransaction.generationStart = generationStart;
        dfTransaction.generationEnd = generationEnd;

        queueingStart = System.currentTimeMillis();
        daemonDI.queue.handleTransaction(ProvenanceQueue.DBOperation.PENDENT_TRANSACTION, dfTransaction);
        queueingEnd = System.currentTimeMillis();

        dfTransaction.queueingStart = queueingStart;
        dfTransaction.queueingEnd = queueingEnd;

        // performance metrics
        daemonDI.parsingTime = daemonDI.parsingTime + (parsingEnd - parsingStart);
        daemonDI.generationTime = daemonDI.generationTime + (generationEnd - generationStart);
        daemonDI.queueingTime = daemonDI.queueingTime + (queueingEnd - queueingStart);
        
        return dataflow.toJSONString();
    }

    @PostMapping(value = "/task")
    public String task(@RequestBody String message) {
        daemonDI.transactionsGenerated++;
        
        long parsingStart;
        long parsingEnd;
        long taskGenStart;
        long taskGenEnd;
        long queueingStart;
        long queueingEnd;
        
        parsingStart = System.currentTimeMillis();
        JSONObject task = pdeHandler.runTaskFunctions(message);
        parsingEnd = System.currentTimeMillis();
        
        taskGenStart = System.currentTimeMillis();
        Transaction taskTransaction = JSONReader.generationTaskTransaction(pdeHandler.getDataflowFileName(), pdeHandler.getPath(), task, DBMS.MONETDB);
        taskGenEnd = System.currentTimeMillis();

        taskTransaction.parsingStart = parsingStart;
        taskTransaction.parsingEnd = parsingEnd;
        taskTransaction.generationStart = taskGenStart;
        taskTransaction.generationEnd = taskGenEnd;

        queueingStart = System.currentTimeMillis();        
        daemonDI.queue.handleTransaction(ProvenanceQueue.DBOperation.PENDENT_TRANSACTION, taskTransaction);
        queueingEnd = System.currentTimeMillis();

        taskTransaction.queueingStart = queueingStart;
        taskTransaction.queueingEnd = queueingEnd;

        // performance metrics
        daemonDI.parsingTime = daemonDI.parsingTime + (parsingEnd - parsingStart);
        daemonDI.generationTime = daemonDI.generationTime + (taskGenEnd - taskGenStart);
        daemonDI.queueingTime = daemonDI.queueingTime + (queueingEnd - queueingStart);

        return task.toJSONString();
    }

    @PostMapping(value = "/dataflow/json")
    public String dataflow_ingest(@RequestBody String payload, @RequestParam(value = "wait", defaultValue = "false") boolean wait) {
        daemonDI.transactionsGenerated++;
        
        long parsingStart;
        long parsingEnd;
        long generationStart;
        long generationEnd;
        long queueingStart;
        long queueingEnd;

        parsingStart = System.currentTimeMillis();
        JSONObject dataflow_json = JSONReader.readDataflowFromRequest(payload);
        parsingEnd = System.currentTimeMillis();

        generationStart = System.currentTimeMillis();
        Transaction dfTransaction = JSONReader.generationDataflowTransaction(null, null, dataflow_json, DBMS.MONETDB);
        dfTransaction.confirmed = wait;
        generationEnd = System.currentTimeMillis();

        dfTransaction.parsingStart = parsingStart;
        dfTransaction.parsingEnd = parsingEnd;
        dfTransaction.generationStart = generationStart;
        dfTransaction.generationEnd = generationEnd;

        queueingStart = System.currentTimeMillis();
        daemonDI.queue.handleTransaction(ProvenanceQueue.DBOperation.PENDENT_TRANSACTION, dfTransaction);
        queueingEnd = System.currentTimeMillis();

        dfTransaction.queueingStart = queueingStart;
        dfTransaction.queueingEnd = queueingEnd;

        // performance metrics
        daemonDI.parsingTime = daemonDI.parsingTime + (parsingEnd - parsingStart);
        daemonDI.generationTime = daemonDI.generationTime + (generationEnd - generationStart);
        daemonDI.queueingTime = daemonDI.queueingTime + (queueingEnd - queueingStart);
        
        if (wait) {
            dataflow_json.put("df_version", awaitCommitted(dfTransaction));
        }
        return dataflow_json.toJSONString();
    }

    @PostMapping(value = "/task/json")
    public String task_ingest(@RequestBody String payload, @RequestParam(value = "wait", defaultValue = "false") boolean wait) {
        daemonDI.transactionsGenerated++;
        
        long parsingStart;
        long parsingEnd;
        long generationStart;
        long generationEnd;
        long queueingStart;
        long queueingEnd;

        parsingStart = System.currentTimeMillis();
        JSONObject task_json = JSONReader.getTaskFromRequest(payload);
        parsingEnd = System.currentTimeMillis();

        generationStart = System.currentTimeMillis();
        if (wait && !task_json.containsKey("df_version")) {
            throw new IllegalArgumentException("Confirmed tasks require an explicit df_version");
        }
        Transaction tkTransaction = JSONReader.generationTaskTransaction(null, null, task_json, DBMS.MONETDB);
        tkTransaction.confirmed = wait;
        if (task_json.containsKey("df_version") && !wait) {
            throw new IllegalArgumentException("Versioned tasks require wait=true");
        }
        generationEnd = System.currentTimeMillis();

        tkTransaction.parsingStart = parsingStart;
        tkTransaction.parsingEnd = parsingEnd;
        tkTransaction.generationStart = generationStart;
        tkTransaction.generationEnd = generationEnd;

        queueingStart = System.currentTimeMillis();
        daemonDI.queue.handleTransaction(ProvenanceQueue.DBOperation.PENDENT_TRANSACTION, tkTransaction);
        queueingEnd = System.currentTimeMillis();

        tkTransaction.queueingStart = queueingStart;
        tkTransaction.queueingEnd = queueingEnd;

        // performance metrics
        daemonDI.parsingTime = daemonDI.parsingTime + (parsingEnd - parsingStart);
        daemonDI.generationTime = daemonDI.generationTime + (generationEnd - generationStart);
        daemonDI.queueingTime = daemonDI.queueingTime + (queueingEnd - queueingStart);

        if (wait) {
            awaitCommitted(tkTransaction);
        }
        return task_json.toJSONString();
    }

    private Integer awaitCommitted(Transaction transaction) {
        try {
            return transaction.completion.get(60, java.util.concurrent.TimeUnit.SECONDS);
        } catch (InterruptedException failure) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException("Interrupted waiting for provenance", failure);
        } catch (java.util.concurrent.ExecutionException | java.util.concurrent.TimeoutException failure) {
            throw new IllegalStateException("Provenance commit failed or was not acknowledged; do not retry blindly", failure);
        }
    }

    @RequestMapping("/shutdown")
    public void shutDown() {
        Transaction transaction = new Transaction(TransactionType.SHUTDOWN);
        daemonDI.queue.handleTransaction(ProvenanceQueue.DBOperation.PENDENT_TRANSACTION, transaction);
    }

}
